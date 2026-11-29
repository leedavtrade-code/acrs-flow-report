"""Build the stock board: fundamentals + momentum + sector-relative pillar scores + flags."""
import json
import math
from datetime import date

import numpy as np
import pandas as pd

from .. import data as D
from . import fundamentals as F, sec, universe

# pillar -> [(metric, higher_is_better)]
PILLARS = {
    "value": [("earn_yield", True), ("fcf_yield", True), ("ev_ebit", False), ("pegy", False), ("pb_fin", False)],
    "quality": [("roe", True), ("op_margin_or_net", True), ("fscore", True), ("debt_equity", False), ("accruals", False)],
    "growth": [("eps_g3", True), ("rev_g3", True), ("rev_g1", True), ("eps_g1", True)],
    "momentum": [("r12_1", True), ("rs6_sector", True), ("vs_sma200", True)],
}


# Companies that re-registered under a new holding-company CIK: older history lives
# under the predecessor. Facts are merged; the successor wins where both report a period.
PREDECESSOR = {"XOM": 34088}


def merged_facts(facts, ticker, cik):
    d = facts.get(cik)
    if ticker not in PREDECESSOR:
        return d
    old = sec.load(PREDECESSOR[ticker])
    if not old:
        return d
    if not d:
        return old
    m = {"name": d["name"], "cik": d["cik"], "facts": {}}
    for metric in set(d["facts"]) | set(old["facts"]):
        tags = {}
        for src in (old["facts"].get(metric, {}), d["facts"].get(metric, {})):
            for tag, rows in src.items():
                tags.setdefault(tag, []).extend(rows)
        m["facts"][metric] = tags
    return m


def splits(tickers, refresh=False):
    """Yahoo split history {ticker: [(date, ratio)]}, cached."""
    import time
    from datetime import date as _date
    f = D.CACHE / "px" / "splits.json"
    cache = json.loads(f.read_text()) if f.exists() else {}
    fresh = f.exists() and time.time() - f.stat().st_mtime < 3 * 86400 and not refresh
    if not fresh:
        import requests
        for t in tickers:
            try:
                r = requests.get(D.URL.format(t=t), params={"range": "10y", "interval": "3mo", "events": "split"},
                                 headers={"User-Agent": "Mozilla/5.0"}, timeout=30)
                ev = r.json()["chart"]["result"][0].get("events", {}).get("splits", {})
                cache[t] = sorted([_date.fromtimestamp(v["date"]).isoformat(), v["numerator"] / v["denominator"]]
                                  for v in ev.values() if v.get("denominator"))
            except Exception:
                cache.setdefault(t, [])
            time.sleep(0.12)
        f.write_text(json.dumps(cache))
    return {t: [(_date.fromisoformat(d), r) for d, r in v] for t, v in cache.items()}


def _prices(tickers, start="2021-01-01"):
    old = D.CACHE
    D.CACHE = old / "px"
    try:
        frames = {}
        for t in tickers:
            try:
                frames[t] = D.load([t], start, max_age_hours=20)[t]
            except Exception:
                pass
    finally:
        D.CACHE = old
    close = pd.DataFrame({t: f["adjclose"] for t, f in frames.items()})
    raw = pd.DataFrame({t: f["close"] for t, f in frames.items()})
    idx = D.completed_sessions(close.index)
    return close.loc[idx].ffill(limit=5), raw.loc[idx].ffill(limit=5)


def momentum(close, etf_close, t, etf, asof_i=-1):
    c = close[t].dropna()
    if len(c) < 260:
        return {}
    p = c.iloc[asof_i]
    out = {
        "r12_1": c.iloc[-22] / c.iloc[-253] - 1,
        "r6": p / c.iloc[-127] - 1,
        "r1": p / c.iloc[-22] - 1,
        "vs_sma200": p / c.iloc[-200:].mean() - 1,
        "off_high": p / c.iloc[-252:].max() - 1,
        "vol": float(np.log(c).diff().iloc[-63:].std() * math.sqrt(252)),
    }
    if etf in etf_close:
        e = etf_close[etf].dropna()
        e = e.reindex(c.index).ffill()
        if np.isfinite(e.iloc[-127]):
            out["rs6_sector"] = (p / c.iloc[-127]) / (e.iloc[-1] / e.iloc[-127]) - 1
    out["spark"] = [round(float(x), 2) for x in c.iloc[-252::5].values]
    return out


def _pct_rank(s, higher):
    r = s.rank(pct=True)
    return r if higher else 1 - r + 1 / max(1, s.notna().sum())


def score(df):
    df = df.copy()
    df["op_margin_or_net"] = df["op_margin"].fillna(df["net_margin"])
    df["pb_fin"] = np.where(df["sector"].isin(F.FINANCIAL_SECTORS), df["pb"], np.nan)
    for pillar, comps in PILLARS.items():
        parts = []
        for m, hib in comps:
            col = pd.to_numeric(df[m], errors="coerce")
            # rank within sector when the sector has enough names, otherwise across the universe
            r = col.groupby(df["sector"]).transform(
                lambda s: _pct_rank(s, hib) if s.notna().sum() >= 5 else pd.Series(np.nan, index=s.index))
            r = r.fillna(_pct_rank(col, hib).where(col.notna()))
            parts.append(r.rename(m))
        P = pd.concat(parts, axis=1)
        enough = P.notna().sum(axis=1) >= 2
        df[pillar] = P.mean(axis=1).where(enough)
    df["composite"] = df[list(PILLARS)].mean(axis=1, skipna=True).where(df[list(PILLARS)].notna().sum(axis=1) >= 3)
    df["rank"] = df["composite"].rank(ascending=False, method="min")
    return df


def add_crash_risk(df):
    """Attach the calibrated 12-month crash odds for each stock's volatility quintile today,
    and an equal-risk position size relative to the median stock."""
    from .crash import OUT
    if not OUT.exists() or "vol" not in df:
        return df
    cal = json.loads(OUT.read_text())["quintiles"]
    v = pd.to_numeric(df["vol"], errors="coerce")
    q = pd.qcut(v.rank(method="first"), 5, labels=False) + 1
    df["vol_q"] = q
    for k in ("p20", "p30", "p50", "dd_median", "p30_year_min", "p30_year_max"):
        df[f"crash_{k}"] = q.map(lambda x: cal[str(int(x))][k] if pd.notna(x) else np.nan)
    df["size_x"] = (v.median() / v).clip(0.25, 2.0)
    return df


def flags(r, tail):
    f = []
    if r.get("pegy") is not None and np.isfinite(r["pegy"]) and 0 < r["pegy"] < 1:
        f.append(("good", "PEGY < 1"))
    if r.get("eps") is not None and r["eps"] <= 0:
        f.append(("bad", "Loss-making"))
    if (r.get("value") or 0) > 0.7 and (r.get("eps_g1") or 0) < 0 and (r.get("momentum") or 1) < 0.3:
        f.append(("bad", "Value-trap risk"))
    if (r.get("dilution") or 0) > 0.03:
        f.append(("bad", "Diluting"))
    if r["sector"] not in F.FINANCIAL_SECTORS and (r.get("debt_equity") or 0) > 2:
        f.append(("bad", "High leverage"))
    if (r.get("accruals") or 0) > 0.08:
        f.append(("bad", "Weak cash conversion"))
    if (r.get("stale_days") or 0) > 150:
        f.append(("warn", f"SEC data ends {r.get('eps_period_end')}"))
    if (r.get("fscore") or 0) >= 8:
        f.append(("good", f"F-score {int(r['fscore'])}"))
    if r.get("eps_derived"):
        f.append(("warn", "EPS derived (NI ÷ shares)"))
    if r.get("sector_etf") in tail.get("held", []):
        f.append(("good", "Sector held by ACRS2"))
    elif r.get("sector_etf") in tail.get("eligible", []):
        f.append(("good", "Sector in uptrend"))
    elif r.get("sector_etf") in tail.get("downtrend", []):
        f.append(("warn", "Sector in downtrend"))
    if r.get("vol_q") == 5:
        f.append(("bad", f"High crash risk ({r['crash_p30']*100:.0f}%)"))
    elif r.get("vol_q") == 1:
        f.append(("good", "Low crash risk"))
    if (r.get("vs_sma200") or 0) < 0:
        f.append(("warn", "Below 200-day"))
    return f


def build(rotation=None, refresh=False):
    u = universe.load(refresh)
    facts = sec.load_many(list(u.cik), refresh=refresh, progress=False)
    close, raw = _prices(list(u.yahoo))
    spl = splits(list(u.yahoo), refresh)
    etfs = D.load(list(universe.SECTOR_ETF.values()), "1998-12-01")
    etf_close = pd.DataFrame({t: f["adjclose"] for t, f in etfs.items()})
    asof_ts = close.index[-1]
    asof = asof_ts.date()
    rows = []
    for _, s in u.iterrows():
        d = merged_facts(facts, s.ticker, s.cik)
        if s.yahoo not in raw or d is None:
            continue
        px = raw[s.yahoo].dropna()
        if px.empty:
            continue
        price = float(px.iloc[-1])
        d = {**d, "facts": {**d["facts"], "_splits": spl.get(s.yahoo, [])}}
        try:
            m = F.metrics(d, price, asof, s.sector)
        except Exception as e:   # one bad filing set must not stop the board
            m = None
        rec = {"ticker": s.ticker, "name": s["name"], "sector": s.sector, "industry": s.industry,
               "sector_etf": s.sector_etf, "price": price}
        if m:
            rec.update(m)
        else:
            rec["no_fundamentals"] = True
        rec.update(momentum(close, etf_close, s.yahoo, s.sector_etf))
        rows.append(rec)
    df = score(pd.DataFrame(rows))
    df = add_crash_risk(df)
    tail = rotation or {}
    recs = []
    for r in df.to_dict("records"):
        r = {k: (None if isinstance(v, float) and not math.isfinite(v) else v) for k, v in r.items()}
        if r.get("fscore") is not None:
            r["fscore"] = int(r["fscore"])
        r["flags"] = flags(r, tail)
        recs.append(r)
    recs.sort(key=lambda r: (r["composite"] is None, -(r["composite"] or 0)))
    return {"as_of": asof.isoformat(), "n": len(recs), "stocks": recs,
            "coverage": sum(1 for r in recs if not r.get("no_fundamentals"))}
