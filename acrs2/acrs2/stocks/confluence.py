"""Do agreeing signals give a more reliable outcome? (experiments.json trial 9)"""
import numpy as np
import pandas as pd

from .. import data as D
from . import backtest as B, research as RS

SIGS = {"value": True, "quality": True, "growth": True, "momentum": True,
        "sue": True, "dilution": False, "gp_assets": True}


def agreement(df, hi=0.7, lo=0.3):
    P = {}
    for s, hib in SIGS.items():
        if s in ("value", "quality", "growth", "momentum"):
            P[s] = df[s]                       # already sector percentiles
        else:
            P[s] = RS._sector_pct(df, s, hib)
    P = pd.DataFrame(P)
    n = P.notna().sum(axis=1)
    bull = (P >= hi).sum(axis=1)
    bear = (P <= lo).sum(axis=1)
    return pd.DataFrame({"ticker": df["ticker"], "n": n, "bull": bull, "bear": bear, "net": bull - bear})


def market_regime(months):
    spy = D.load(["SPY"], "1998-12-01")["SPY"]["adjclose"]
    sma = spy.rolling(200).mean()
    return {t: ("uptrend" if spy.loc[:t].iloc[-1] > sma.loc[:t].iloc[-1] else "downtrend") for t in months}


def panel(h=1):
    scores, months, A, u = RS.load()
    fwd = B.forward_returns(A, months, u, h)
    reg = market_regime(months)
    rows = []
    for t, df in scores.items():
        if t not in fwd:
            continue
        a = agreement(df)
        a = a[a["n"] >= 5]
        r = a["ticker"].map(fwd[t])
        a = a.assign(ret=r).dropna(subset=["ret"])
        if len(a) < 50:
            continue
        a["ex"] = a["ret"] - a["ret"].mean()
        a["beat"] = (a["ex"] > 0).astype(float)
        a["date"], a["regime"] = t, reg[t]
        rows.append(a)
    return pd.concat(rows, ignore_index=True)


def bucket(p):
    return pd.cut(p["net"], [-8, -3, -1, 0, 2, 8], labels=["strong bear (net<=-3)", "bear (-2..-1)", "mixed (0)",
                                                             "bull (1..2)", "strong bull (net>=3)"])


def by_bucket(p, h):
    p = p.assign(b=bucket(p))
    m = p.groupby(["date", "b"], observed=True).agg(ex=("ex", "mean"), beat=("beat", "mean"), n=("ex", "size")).reset_index()
    out = {}
    for b, g in m.groupby("b", observed=True):
        x = g["ex"]
        out[str(b)] = {"ex_ann": x.mean() * 12 / h, "t": B.tstat(x.iloc[::h]), "hit": g["beat"].mean(),
                       "names": g["n"].mean()}
    return out


def by_year(p, label="strong bull (net>=3)"):
    p = p.assign(b=bucket(p).astype(str))
    g = p[p.b == label].groupby(p["date"].dt.year)["ex"].mean()
    return g


def by_regime(p, h):
    p = p.assign(b=bucket(p).astype(str))
    out = {}
    for rg, q in p.groupby("regime"):
        m = q.groupby(["date", "b"])["ex"].mean().unstack()
        out[rg] = {"months": len(m), **{b: (m[b].mean() * 12 / h, B.tstat(m[b].iloc[::h])) for b in m.columns}}
    return out


def decay(p, label="strong bull (net>=3)"):
    p = p.assign(b=bucket(p).astype(str))
    g = p[p.b == label].groupby("date")["ex"].mean()
    x = np.arange(len(g))
    slope = np.polyfit(x, g.values, 1)[0] * 12 * 12     # change in annual excess per year
    return slope


if __name__ == "__main__":
    for h in (1, 3, 12):
        p = panel(h)
        print(f"\n=== horizon {h}m: {p['date'].nunique()} months, {len(p)} stock-months ===")
        for b, v in by_bucket(p, h).items():
            print(f"  {b:24} excess {v['ex_ann']*100:+6.2f}%/yr  t {v['t']:+5.2f}  hit {v['hit']*100:5.1f}%  ~{v['names']:.0f} names")
        if h == 1:
            y = by_year(p)
            yb = by_year(p, "strong bear (net<=-3)")
            print("  strong bull by year:", {k: round(v * 1200, 1) for k, v in y.items()})
            print("  strong bull positive years:", int((y > 0).sum()), "/", len(y))
            print("  strong bear by year:", {k: round(v * 1200, 1) for k, v in yb.items()})
            for rg, v in by_regime(p, h).items():
                print(f"  regime {rg} ({v['months']} months):",
                      {k: (round(x[0] * 100, 2), round(x[1], 2)) for k, x in v.items() if k != "months"})
            print(f"  trend in strong-bull excess: {decay(p)*100:+.2f} pts/yr per year")
