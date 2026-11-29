"""Crash-risk calibration: how often stocks in each volatility quintile fell 20/30/50% within 12 months.

python -m acrs2.stocks.crash  ->  ../ACRS2_Crash_Calibration.json (read by the Stock Lab page)
Verified in experiments.json trial 10: the ordering held in 13/13 years and in both market regimes.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as B, research as RS

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "ACRS2_Crash_Calibration.json"


def calibrate():
    scores, months, A, u = RS.load()
    fdd = B.forward_drawdown(A, months, u)
    rows = []
    for t, df in scores.items():
        if t not in fdd:
            continue
        d = pd.DataFrame({"ticker": df["ticker"], "vol": df["vol63"]})
        d["dd"] = d["ticker"].map(fdd[t])
        d = d.dropna()
        d["q"] = pd.qcut(d["vol"].rank(method="first"), 5, labels=False) + 1
        d["date"] = t
        rows.append(d)
    P = pd.concat(rows, ignore_index=True)
    out = {"start": str(P.date.min().date()), "end": str(P.date.max().date()),
           "stock_months": int(len(P)), "base": {}, "quintiles": {}}
    for th in (0.2, 0.3, 0.5):
        out["base"][f"p{int(th*100)}"] = float((P.dd <= -th).mean())
    for q, g in P.groupby("q"):
        yearly = g.groupby(g.date.dt.year).apply(lambda x: (x.dd <= -0.3).mean())
        out["quintiles"][int(q)] = {
            "p20": float((g.dd <= -0.2).mean()), "p30": float((g.dd <= -0.3).mean()),
            "p50": float((g.dd <= -0.5).mean()), "dd_median": float(g.dd.median()),
            "p30_year_min": float(yearly.min()), "p30_year_max": float(yearly.max()),
            "vol_median": float(g.vol.median()),
        }
    return out


if __name__ == "__main__":
    c = calibrate()
    OUT.write_text(json.dumps(c, indent=1))
    print(json.dumps(c, indent=1))
