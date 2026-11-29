"""python -m acrs2.stocks.run_backtest  ->  prints results, writes ../ACRS2_Stock_Backtest.json"""
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd

from . import backtest as B, history, universe

ROOT = Path(__file__).resolve().parents[3]


def main():
    t0 = time.time()
    scores, A, added, months = B.build_panel()
    u = universe.load()
    print(f"panel: {len(scores)} months, {time.time()-t0:.0f}s", flush=True)
    fwd = {h: B.forward_returns(A, months, u, h) for h in (1, 3, 6, 12)}

    out = {"months": len(scores), "start": str(min(scores).date()), "end": str(max(scores).date())}
    R, IC = B.evaluate(scores, fwd[1])
    ex = R["top_net"] - R["universe"]
    spread = R["Q5"] - R["Q1"]
    ci, p_pos = B.block_boot(ex)
    roll12 = (1 + R["top_net"]).rolling(12).apply(np.prod, raw=True) - (1 + R["universe"]).rolling(12).apply(np.prod, raw=True)
    out["composite"] = {
        "quintiles_ann": {q: B.ann(R[q]) for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]},
        "universe_ann": B.ann(R["universe"]), "top_net_ann": B.ann(R["top_net"]),
        "excess_ann_arith": ex.mean() * 12, "excess_t": B.tstat(ex),
        "excess_ci90": list(ci), "p_excess_pos_boot": p_pos,
        "months_top_beats": float((ex > 0).mean()),
        "rolling12_top_beats": float((roll12.dropna() > 0).mean()),
        "spread_ann": spread.mean() * 12, "spread_t": B.tstat(spread),
        "ic_mean": IC.mean(), "ic_t": B.tstat(IC), "ic_pos": float((IC > 0).mean()),
        "turnover": R["turnover"].mean(), "avg_names": R["n"].mean(),
        "top_maxdd": float(((1 + R["top_net"]).cumprod() / (1 + R["top_net"]).cumprod().cummax() - 1).min()),
        "univ_maxdd": float(((1 + R["universe"]).cumprod() / (1 + R["universe"]).cumprod().cummax() - 1).min()),
    }
    yr = pd.DataFrame({"top": R["top_net"], "univ": R["universe"]})
    yearly = yr.groupby(yr.index.year).apply(lambda g: pd.Series({"top": (1 + g.top).prod() - 1,
                                                                   "univ": (1 + g.univ).prod() - 1}))
    out["yearly"] = {int(y): {"top": float(r.top), "univ": float(r.univ)} for y, r in yearly.iterrows()}
    per = []
    for a, b in [("2013", "2016"), ("2017", "2020"), ("2021", "2023"), ("2024", "2026")]:
        e = ex.loc[a:b]
        ic = IC.loc[a:b]
        n_miss = np.mean([history.missing_on(added, d.date()) for d in e.index])
        per.append({"period": f"{a}-{b}", "excess_ann": e.mean() * 12, "excess_t": B.tstat(e),
                    "ic": ic.mean(), "ic_t": B.tstat(ic), "missing_names": n_miss})
    out["periods"] = per
    out["horizons"] = {}
    for h in (1, 3, 6, 12):
        _, ic = B.evaluate(scores, fwd[h])
        step = ic.iloc[::h]                      # non-overlapping for the t-stat
        out["horizons"][h] = {"ic": ic.mean(), "ic_t_nonoverlap": B.tstat(step), "n": len(step)}
    out["pillars"] = {}
    for k in ["value", "quality", "growth", "momentum"]:
        r, ic = B.evaluate(scores, fwd[1], key=k)
        e = r["top_net"] - r["universe"]
        out["pillars"][k] = {"excess_ann": e.mean() * 12, "excess_t": B.tstat(e), "ic": ic.mean(),
                             "ic_t": B.tstat(ic), "spread_ann": (r["Q5"] - r["Q1"]).mean() * 12,
                             "q_ann": {q: B.ann(r[q]) for q in ["Q1", "Q2", "Q3", "Q4", "Q5"]}}
    eq = pd.DataFrame({"top": (1 + R["top_net"]).cumprod(), "univ": (1 + R["universe"]).cumprod(),
                       "q1": (1 + R["Q1"]).cumprod()})
    out["curve"] = {"date": [d.strftime("%Y-%m") for d in eq.index], **{c: eq[c].round(4).tolist() for c in eq}}
    out["ic_series"] = {"date": [d.strftime("%Y-%m") for d in IC.index], "ic": IC.round(4).tolist()}
    Path(ROOT / "ACRS2_Stock_Backtest.json").write_text(json.dumps(out, indent=1, default=float))
    c = out["composite"]
    print(json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in c.items()
                      if not isinstance(v, (dict, list))}, indent=1))
    print("quintiles:", {k: round(v, 4) for k, v in c["quintiles_ann"].items()}, "universe", round(c["universe_ann"], 4))
    print("CI90 excess:", [round(x, 4) for x in c["excess_ci90"]])
    for p in per:
        print("period", {k: (round(v, 3) if isinstance(v, float) else v) for k, v in p.items()})
    for h, v in out["horizons"].items():
        print("horizon", h, {k: round(x, 4) if isinstance(x, float) else x for k, x in v.items()})
    for k, v in out["pillars"].items():
        print("pillar", k, {a: round(b, 4) for a, b in v.items() if not isinstance(b, dict)})
    print("yearly:", {y: (round(v["top"], 3), round(v["univ"], 3)) for y, v in out["yearly"].items()})
    print(f"done {time.time()-t0:.0f}s")


if __name__ == "__main__":
    main()
