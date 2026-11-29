"""Single-signal tests on the development window. The holdout is only read by `holdout()`."""
import pickle

import numpy as np
import pandas as pd

from . import backtest as B, universe
from ..data import CACHE

DEV_END = pd.Timestamp("2021-12-31")
SIGNALS = {"sue": True, "dilution": False, "gp_assets": True}     # True = higher is better


def _sector_pct(df, col, higher):
    s = pd.to_numeric(df[col], errors="coerce")
    r = s.groupby(df["sector"]).transform(lambda x: x.rank(pct=True) if x.notna().sum() >= 5 else x * np.nan)
    r = r.fillna(s.rank(pct=True).where(s.notna()))
    return r if higher else 1 - r


def load():
    P = pickle.load(open(CACHE / "panel.pkl", "rb"))
    u = universe.load()
    A, _, _ = B._load_prices(list(u.yahoo))
    return P["scores"], P["months"], A, u


def signal_panel(scores, name, higher):
    out = {}
    for t, df in scores.items():
        d = df[["ticker", "sector", name]].copy()
        d["composite"] = _sector_pct(d, name, higher)
        out[t] = d[["ticker", "composite"]]
    return out


def summarize(R, IC):
    ex = R["top_net"] - R["universe"]
    return {"months": len(R), "Q": {q: round(B.ann(R[q]) * 100, 1) for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]},
            "univ": round(B.ann(R["universe"]) * 100, 1), "excess": round(ex.mean() * 1200, 2),
            "excess_t": round(B.tstat(ex), 2), "ic": round(IC.mean(), 4), "ic_t": round(B.tstat(IC), 2),
            "turnover": round(R["turnover"].mean(), 2)}


def crash_panel(scores):
    out = {}
    for t, df in scores.items():
        parts = [df["vol63"].rank(pct=True), 1 - df["fscore"].rank(pct=True),
                 df["accruals"].rank(pct=True), df["debt_equity"].rank(pct=True)]
        P = pd.concat(parts, axis=1)
        risk = P.mean(axis=1).where(P.notna().sum(axis=1) >= 2)
        out[t] = pd.DataFrame({"ticker": df["ticker"], "risk": risk})
    return out


def crash_rates(risk, fdd, months_sel, thresh=-0.30):
    rows = []
    for t in months_sel:
        if t not in fdd or t not in risk:
            continue
        d = risk[t].dropna().copy()
        d["dd"] = d["ticker"].map(fdd[t])
        d = d.dropna()
        if len(d) < 50:
            continue
        d["q"] = pd.qcut(d["risk"].rank(method="first"), 5, labels=False) + 1
        g = d.groupby("q")["dd"].apply(lambda x: (x <= thresh).mean())
        rows.append({"date": t, **{f"Q{k}": g.get(k) for k in range(1, 6)}, "all": (d["dd"] <= thresh).mean()})
    return pd.DataFrame(rows).set_index("date")


def run(window="dev"):
    scores, months, A, u = load()
    sel = [t for t in months if (t <= DEV_END) == (window == "dev")]
    sc = {t: scores[t] for t in sel if t in scores}
    fwd = B.forward_returns(A, months, u, 1)
    res = {}
    for name, hib in SIGNALS.items():
        R, IC = B.evaluate(signal_panel(sc, name, hib), fwd)
        res[name] = summarize(R, IC)
    # crash: in dev, only months whose 12-month outcome window ends inside dev
    fdd = B.forward_drawdown(A, months, u)
    csel = [t for t in sel if window != "dev" or t <= DEV_END - pd.DateOffset(months=12)]
    cr = crash_rates(crash_panel({t: scores[t] for t in csel if t in scores}), fdd, csel)
    res["crash_risk"] = {"months": len(cr), **{k: round(cr[k].mean() * 100, 1) for k in cr.columns},
                         "ratio_Q5_Q1": round(cr["Q5"].mean() / cr["Q1"].mean(), 2),
                         "months_Q5_gt_Q1": round(float((cr["Q5"] > cr["Q1"]).mean()), 2)}
    return res


if __name__ == "__main__":
    import json
    import sys
    print(json.dumps(run(sys.argv[1] if len(sys.argv) > 1 else "dev"), indent=1))
