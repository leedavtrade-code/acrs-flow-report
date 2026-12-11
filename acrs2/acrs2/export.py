"""Export the ACRS2 rotation rules and reference outputs for an external simulator.

python -m acrs2.export  ->  acrs2/strategy.json, acrs2/reference/{signals.csv, nav_daily.csv, holdings_daily.csv}
"""
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, data, engine, stats
from .analyze import is_month_end

PKG = Path(__file__).resolve().parents[1]
REF = PKG / "reference"


def main():
    REF.mkdir(exist_ok=True)
    p = config.DEFAULT
    fr = data.load(config.ALL_TICKERS, config.START)
    O, C, cash = data.panels(fr)
    res = engine.run(O, C, cash, p)
    nav, W = res["nav"], res["weights"]
    idx = C.index

    spec = {
        "name": "ACRS2 rotation", "version": "2026-11-30 (10% cap)", "frozen_from": config.FREEZE,
        "params": {k: (list(v) if isinstance(v, tuple) else v) for k, v in asdict(p).items()},
        "universe": {"countries": config.COUNTRIES, "us_sectors": config.SECTORS},
        "defensive": config.DEFENSIVE, "cash_rate_series": config.CASH_RATE,
        "calendar": "NYSE trading days (SPY's trading days)",
        "prices": "daily total-return adjusted close; open adjusted by the same factor (adjclose/close)",
        "signal_time": "close of the last trading day of each calendar month",
        "execution": "open of the next trading day; full rebalance to target weights",
        "cost": f"{p.cost_bps:g} bps of traded notional (each buy or sell)",
        "cash_return": "^IRX (13-week T-bill yield, %) / 100 / 252 per trading day",
        "formulas": {
            "vol": f"stdev of daily log returns over the last {p.vol_window} sessions x sqrt(252)",
            "momentum": "mean of (C_t / C_(t-L) - 1) for L in lookbacks (trading days)",
            "score": "momentum / vol",
            "trend_gate": f"C_t > mean of the last {p.sma} closes",
            "abs_momentum_gate": "C_t / C_(t-252) - 1 > T-bill compounded return over the same 252 sessions",
            "eligible": "both gates true and score, vol defined (needs >= 252 sessions of history)",
            "selection": (f"rank eligible by score, descending. Keep current holdings that are eligible and ranked <= "
                          f"{p.top_k + p.buffer} (best-ranked first, max {p.top_k}); fill remaining slots with the "
                          f"best-ranked names not held, up to {p.top_k}."),
            "weight_per_pick": f"(1/{p.top_k}) x min(1, {p.target_vol} / vol)",
            "leftover": f"1 - sum(pick weights) -> {config.DEFENSIVE} if {config.DEFENSIVE} passes both gates "
                        f"(200-day trend and 12-month return > T-bills), otherwise cash",
        },
        "reference_backtest": {k: (float(v) if isinstance(v, (float, np.floating)) else str(v))
                               for k, v in stats.summary(nav, cash, res["turnover"]).items()
                               if k not in ("yearly", "drawdown")},
    }
    (PKG / "strategy.json").write_text(json.dumps(spec, indent=1))

    rows = []
    for e in res["log"]:
        d = e["date"]
        i = idx.get_loc(d)
        rows.append({"signal_date": d.date(), "month_end": is_month_end(d),
                     "execute_open": idx[i + 1].date() if i + 1 < len(idx) else "next session",
                     "picks": " ".join(e["picks"]), "n_eligible": e["n_eligible"],
                     **{t: round(float(w), 6) for t, w in e["weights"].items()},
                     "CASH": round(1 - sum(e["weights"].values()), 6)})
    S = pd.DataFrame(rows).fillna(0.0)
    S.to_csv(REF / "signals.csv", index=False)

    spy = C["SPY"].loc[nav.index]
    pd.DataFrame({"acrs2_nav": nav.round(6), "spy_total_return": (spy / spy.iloc[0]).round(6)}).to_csv(
        REF / "nav_daily.csv", index_label="date")
    W.loc[:, (W.abs() > 1e-9).any()].round(5).to_csv(REF / "holdings_daily.csv", index_label="date")
    print(f"wrote strategy.json and reference/ ({len(S)} signals, {len(nav)} days, {nav.index[0].date()} to {nav.index[-1].date()})")
    print(S.tail(3).to_string())


if __name__ == "__main__":
    main()
