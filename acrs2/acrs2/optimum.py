"""Trial 13: choose the rotation volatility cap by its bad-case outcome under uncertainty.

python -m acrs2.optimum
"""
from dataclasses import replace
from itertools import product

import numpy as np
import pandas as pd

from . import config, data, engine, stats

CAPS = [0.08, 0.10, 0.12, 0.15, 0.18, 0.20, 0.25, 9.99]      # 9.99 = no cap
LABEL = {c: ("no cap" if c > 1 else f"{int(round(c*100))}% cap") for c in CAPS}
YEARS, DAYS, SIMS, BLOCK = 10, 2520, 5000, 63
SHOCK, SHOCKS_PER_DECADE = -0.15, 1


def run_cap(O, C, cash, cap, base=config.DEFAULT):
    r = engine.run(O, C, cash, replace(base, target_vol=cap))
    risky = r["weights"].drop(columns=[config.DEFENSIVE]).sum(axis=1)
    return r["nav"], risky


def history(navs, cash):
    rows = {}
    for c, n in navs.items():
        s = stats.summary(n, cash)
        r12 = (n / n.shift(252) - 1).dropna()
        rows[LABEL[c]] = {"CAGR": s["cagr"], "vol": s["vol"], "Sharpe": s["sharpe"], "worst drop": s["max_dd"],
                          "worst year": s["worst_year"], "best year": s["best_year"], "worst 12m": r12.min()}
    return pd.DataFrame(rows).T


def simulate(rets, expo, stress, seed=1, sims=SIMS):
    """Block-bootstrap 10-year paths; returns terminal wealth and max drawdown per sim and cap."""
    R, E = rets.values, expo.values
    T, K = R.shape
    rng = np.random.default_rng(seed)
    nb = DAYS // BLOCK + 1
    W = np.empty((sims, K))
    DD = np.empty((sims, K))
    for s in range(sims):
        st = rng.integers(0, T - BLOCK, nb)
        ix = (st[:, None] + np.arange(BLOCK)).ravel()[:DAYS]
        r = R[ix].copy()
        if stress:
            n_sh = rng.poisson(SHOCKS_PER_DECADE * YEARS / 10)
            for d in rng.integers(0, DAYS, n_sh):
                r[d] = (1 + r[d]) * (1 + SHOCK * E[ix[d]]) - 1
        nav = np.cumprod(1 + r, axis=0)
        W[s] = nav[-1]
        DD[s] = (nav / np.maximum.accumulate(nav, axis=0) - 1).min(axis=0)
    return W, DD


def summarize(W, DD, cols):
    cagr = W ** (1 / YEARS) - 1
    out = {}
    for k, c in enumerate(cols):
        out[c] = {"worst 1% CAGR": np.percentile(cagr[:, k], 1), "bad case (5%) CAGR": np.percentile(cagr[:, k], 5),
                  "median CAGR": np.median(cagr[:, k]), "good case (95%) CAGR": np.percentile(cagr[:, k], 95),
                  "best 1% CAGR": np.percentile(cagr[:, k], 99),
                  "P(lose money over 10y)": (W[:, k] < 1).mean(),
                  "median worst drop": np.median(DD[:, k]), "bad-case worst drop (5%)": np.percentile(DD[:, k], 5),
                  "P(drop > 30%)": (DD[:, k] < -0.30).mean(), "W5": np.percentile(W[:, k], 5)}
    return pd.DataFrame(out).T


def main():
    fr = data.load(config.ALL_TICKERS, config.START)
    O, C, cash = data.panels(fr)
    navs, expos = {}, {}
    for c in CAPS:
        navs[c], expos[c] = run_cap(O, C, cash, c)
    start = max(n.index[0] for n in navs.values())
    spy = C["SPY"].loc[start:]
    ref = {"SPY": spy / spy.iloc[0],
           "60/40 SPY/IEF": engine.backtest(O, C, cash, engine.fixed_policy({"SPY": .6, "IEF": .4}),
                                            engine.rebalance_dates(C.index), 10, start=pd.Timestamp("2002-08-30"))["nav"]}
    pd.set_option("display.width", 200)
    fmt = lambda df: df.map(lambda v: f"{v*100:6.1f}%" if abs(v) < 5 else f"{v:5.2f}")
    print("1) HISTORY 1999-2026")
    H = history(navs, cash)
    sp = stats.summary(ref["SPY"], cash)
    H.loc["SPY"] = [sp["cagr"], sp["vol"], sp["sharpe"], sp["max_dd"], sp["worst_year"], sp["best_year"],
                    (ref["SPY"] / ref["SPY"].shift(252) - 1).min()]
    H["Sharpe"] = H["Sharpe"].astype(float)
    print(fmt(H.drop(columns=["Sharpe"])).assign(Sharpe=H["Sharpe"].round(2)).to_string())

    cols = [LABEL[c] for c in CAPS] + ["SPY"]
    rets = pd.DataFrame({LABEL[c]: navs[c].loc[start:].pct_change() for c in CAPS} | {"SPY": ref["SPY"].pct_change()}).dropna()
    expo = pd.DataFrame({LABEL[c]: expos[c].reindex(rets.index).ffill() for c in CAPS} | {"SPY": pd.Series(1.0, index=rets.index)})
    res = {}
    for stress in (False, True):
        W, DD = simulate(rets, expo, stress)
        S = summarize(W, DD, cols)
        res[stress] = S
        print(f"\n{'3) STRESSED' if stress else '2) PLAIN'} SIMULATION: {SIMS} ten-year futures"
              + (" + one surprise -15% overnight shock per decade on the invested part" if stress else ""))
        print(fmt(S.drop(columns=["W5"])).to_string())

    print("\n4) PARAMETER UNCERTAINTY: rank of each cap by stressed bad-case wealth, across 18 setting variants")
    variants = [replace(config.DEFAULT, lookbacks=lb, sma=sma, top_k=k)
                for lb, sma, k in product([(126, 252), (63, 126, 252), (21, 63, 126, 252)], [150, 200], [3, 5, 7])]
    top2 = {LABEL[c]: 0 for c in CAPS}
    best = {LABEL[c]: 0 for c in CAPS}
    for v in variants:
        vn, ve = {}, {}
        for c in CAPS:
            vn[c], ve[c] = run_cap(O, C, cash, c, v)
        st = max(n.index[0] for n in vn.values())
        vr = pd.DataFrame({LABEL[c]: vn[c].loc[st:].pct_change() for c in CAPS}).dropna()
        vx = pd.DataFrame({LABEL[c]: ve[c].reindex(vr.index).ffill() for c in CAPS})
        W, DD = simulate(vr, vx, True, seed=7, sims=1500)
        w5 = pd.Series(np.percentile(W, 5, axis=0), index=vr.columns).sort_values(ascending=False)
        best[w5.index[0]] += 1
        for c in w5.index[:2]:
            top2[c] += 1
    print("   ranked #1:", best)
    print("   in top 2: ", top2)

    print("\n5) SUB-PERIODS: CAGR minus the 12% cap (%/yr)")
    base = navs[0.12]
    for a, b in [("2000", "2009"), ("2010", "2019"), ("2020", "2026")]:
        row = []
        for c in CAPS:
            n, m = navs[c].loc[a:b], base.loc[a:b]
            row.append(f"{LABEL[c]} {((n.iloc[-1]/n.iloc[0])**(252/len(n)) - (m.iloc[-1]/m.iloc[0])**(252/len(m)))*100:+.2f}")
        print(f"   {a}-{b}: " + " | ".join(row))
    S = res[True].drop(index="SPY")
    print("\nOPTIMUM CANDIDATE (highest stressed bad-case 10-year wealth):", S["W5"].idxmax(),
          "| stressed W5 by cap:", {k: round(v, 3) for k, v in S["W5"].items()})


if __name__ == "__main__":
    main()
