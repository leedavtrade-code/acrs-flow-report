"""Point-in-time backtest of the Stock Lab composite score.

At every month-end t:
  * universe = today's S&P 500 members whose index entry date <= t;
  * fundamentals = SEC facts *filed* <= t, per-share data on the share basis of date t;
  * prices <= t;
  * the score is computed with exactly the live code (screen.score).
Forward returns start at the close one trading day after t (no same-close trading).
"""
import json
import math
from concurrent.futures import ProcessPoolExecutor
from datetime import date

import numpy as np
import pandas as pd

from .. import data as D
from . import fundamentals as F, history, screen, sec, universe

START = "2013-01-31"
_G = {}


def _load_prices(tickers):
    adj, close, splits = {}, {}, {}
    for t in tickers:
        f = history.PXL / f"{t}.json"
        if not f.exists():
            continue
        d = json.loads(f.read_text())
        idx = pd.to_datetime(d["date"])
        adj[t] = pd.Series(d["adj"], index=idx, dtype=float)
        close[t] = pd.Series(d["close"], index=idx, dtype=float)
        splits[t] = [(date.fromisoformat(a), r) for a, r in d["splits"]]
    A = pd.DataFrame(adj).sort_index()
    C = pd.DataFrame(close).sort_index()
    A = A[~A.index.duplicated()]
    C = C[~C.index.duplicated()]
    return A, C, splits


def _init(state):
    _G.update(state)


def _month(t):
    """Score every eligible stock at month-end t (runs in a worker)."""
    u, A, C, splits, facts, added, etf = (_G[k] for k in ("u", "A", "C", "splits", "facts", "added", "etf"))
    d = t.date()
    members = history.members_on(added, d)
    i = A.index.get_indexer([t], method="pad")[0]
    rows = []
    for _, s in u.iterrows():
        if s.ticker not in members or s.yahoo not in A.columns:
            continue
        a = A[s.yahoo].iloc[: i + 1].dropna()
        if len(a) < 260 or a.index[-1] < t - pd.Timedelta(days=7):
            continue
        fct = facts.get(s.cik)
        if not fct:
            continue
        # Yahoo's close is restated for every later split; put it back on date-t share basis
        later = math.prod(r for sd, r in splits.get(s.yahoo, []) if sd > d)
        price_t = float(C[s.yahoo].iloc[: i + 1].dropna().iloc[-1]) * later
        ff = {**fct, "facts": {**fct["facts"], "_splits": [x for x in splits.get(s.yahoo, []) if x[0] <= d]}}
        try:
            m = F.metrics(ff, price_t, d, s.sector)
        except Exception:
            m = None
        if not m:
            continue
        rec = {"ticker": s.ticker, "sector": s.sector, **{k: v for k, v in m.items()
               if not isinstance(v, (list, dict))}}
        p = a.iloc[-1]
        rec["r12_1"] = a.iloc[-22] / a.iloc[-253] - 1
        rec["vs_sma200"] = p / a.iloc[-200:].mean() - 1
        rec["vol63"] = float(np.log(a).diff().iloc[-63:].std() * math.sqrt(252))
        e = etf.get(s.sector_etf)
        if e is not None:
            e = e.loc[:t].dropna()
            if len(e) > 127:
                rec["rs6_sector"] = (p / a.iloc[-127]) / (e.iloc[-1] / e.iloc[-127]) - 1
        rows.append(rec)
    if not rows:
        return t, None
    df = screen.score(pd.DataFrame(rows))
    keep = ["ticker", "sector", "composite", "value", "quality", "growth", "momentum", "stale_days",
            "sue", "dilution", "gp_assets", "vol63", "fscore", "accruals", "debt_equity", "pe", "r12_1"]
    return t, df[[k for k in keep if k in df.columns]]


def build_panel(workers=4):
    u = universe.load()
    facts = {c: sec.load(c) for c in u.cik}
    for tk, old in screen.PREDECESSOR.items():
        cik = int(u.loc[u.ticker == tk, "cik"].iloc[0])
        facts[cik] = screen.merged_facts(facts, tk, cik)
    A, C, splits = _load_prices(list(u.yahoo))
    etfs = D.load(list(universe.SECTOR_ETF.values()), "1998-12-01")
    etf = {t: f["adjclose"] for t, f in etfs.items()}
    added = history.membership()
    me = A.loc[START:].index.to_series().groupby([A.loc[START:].index.year, A.loc[START:].index.month]).max()
    months = list(pd.DatetimeIndex(me.values))[:-1]            # last month has no forward return yet
    state = {"u": u, "A": A, "C": C, "splits": splits, "facts": facts, "added": added, "etf": etf}
    scores = {}
    with ProcessPoolExecutor(workers, initializer=_init, initargs=(state,)) as ex:
        for t, df in ex.map(_month, months, chunksize=4):
            if df is not None:
                scores[t] = df
    return scores, A, added, months


def forward_drawdown(A, months, u, days=252):
    """Worst peak-to-trough drop over the next ~12 months, from the day after t."""
    out = {}
    ymap = dict(zip(u.ticker, u.yahoo))
    idx = A.index
    for t in months:
        i0 = idx.get_indexer([t], method="pad")[0] + 1
        if i0 + days > len(idx):
            continue
        w = A.iloc[i0:i0 + days]
        dd = (w / w.cummax() - 1).min()
        out[t] = pd.Series({tk: dd.get(y, np.nan) for tk, y in ymap.items()})
    return out


def forward_returns(A, months, u, horizon=1):
    """Total return from the close 1 day after t to the close 1 day after t+h months."""
    out = {}
    idx = A.index
    ymap = dict(zip(u.ticker, u.yahoo))
    for k, t in enumerate(months):
        if k + horizon >= len(months) + 1:
            break
        i0 = idx.get_indexer([t], method="pad")[0] + 1
        t1 = months[k + horizon] if k + horizon < len(months) else idx[-1]
        i1 = idx.get_indexer([t1], method="pad")[0] + 1
        if i1 >= len(idx) or i0 >= len(idx):
            continue
        r = A.iloc[i1] / A.iloc[i0] - 1
        out[t] = pd.Series({tk: r.get(y, np.nan) for tk, y in ymap.items()})
    return out


def evaluate(scores, fwd, key="composite", n_q=5, cost_bps=10.0):
    """Quintile returns, top-minus-universe, rank IC and turnover."""
    rows, ics, prev_top = [], [], set()
    for t, df in scores.items():
        if t not in fwd:
            continue
        r = fwd[t]
        d = df[["ticker", key]].dropna().copy()
        d["ret"] = d["ticker"].map(r)
        d = d.dropna()
        if len(d) < 50:
            continue
        d["q"] = pd.qcut(d[key].rank(method="first"), n_q, labels=False) + 1
        q = d.groupby("q")["ret"].mean()
        top = set(d.loc[d.q == n_q, "ticker"])
        turnover = 1 - len(top & prev_top) / max(1, len(top)) if prev_top else 1.0
        prev_top = top
        univ = d["ret"].mean()
        rows.append({"date": t, **{f"Q{k}": q.get(k, np.nan) for k in range(1, n_q + 1)},
                     "universe": univ, "n": len(d), "turnover": turnover,
                     "top_net": q.get(n_q) - 2 * turnover * cost_bps / 1e4})
        ics.append({"date": t, "ic": d[key].rank().corr(d["ret"].rank())})
    R = pd.DataFrame(rows).set_index("date")
    IC = pd.DataFrame(ics).set_index("date")["ic"]
    return R, IC


def ann(m):
    m = pd.Series(m).dropna()
    return (1 + m).prod() ** (12 / len(m)) - 1 if len(m) else np.nan


def tstat(x):
    x = pd.Series(x).dropna()
    return x.mean() / x.std(ddof=1) * math.sqrt(len(x)) if len(x) > 2 else np.nan


def block_boot(x, block=12, reps=4000, seed=11):
    x = pd.Series(x).dropna().values
    rng = np.random.default_rng(seed)
    n = len(x)
    nb = int(math.ceil(n / block))
    sims = np.empty(reps)
    for k in range(reps):
        st = rng.integers(0, n - block, nb)
        s = np.concatenate([x[a:a + block] for a in st])[:n]
        sims[k] = s.mean() * 12
    return np.percentile(sims, [5, 50, 95]), float((sims > 0).mean())
