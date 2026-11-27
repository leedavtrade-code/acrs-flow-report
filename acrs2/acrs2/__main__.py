"""python -m acrs2 [--refresh] [--no-grid] [--out PATH]"""
import argparse
import json
from pathlib import Path

import numpy as np

from .analyze import run_all
from .report import render

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="acrs2")
    ap.add_argument("--refresh", action="store_true", help="re-download all data")
    ap.add_argument("--no-grid", action="store_true", help="skip the 54-variant robustness grid")
    ap.add_argument("--out", default=str(ROOT / "ACRS2_Report.html"))
    a = ap.parse_args(argv)
    R = run_all(refresh=a.refresh, grid=not a.no_grid)
    Path(a.out).write_text(render(R), encoding="utf-8")
    snap = {
        "as_of": R["as_of"].strftime("%Y-%m-%d"),
        "held_since": R["current"]["date"].strftime("%Y-%m-%d"),
        "weights_now": {k: round(v, 4) for k, v in R["weights_now"].items()},
        "target_if_rebalanced": {k: round(float(v), 4) for k, v in R["preview"]["weights"].items()},
        "summary": {k: {m: (round(float(s[m]), 4) if np.isfinite(s[m]) else None)
                        for m in ("cagr", "vol", "sharpe", "max_dd", "worst_year")}
                    for k, s in R["summaries"].items()},
        "deflated_sharpe": round(float(R["dsr"]["dsr"]), 3),
        "n_trials": R["dsr"]["n_trials"],
    }
    (Path(a.out).with_suffix(".json")).write_text(json.dumps(snap, indent=1))
    print(f"wrote {a.out}")
    print(json.dumps(snap, indent=1))


if __name__ == "__main__":
    main()
