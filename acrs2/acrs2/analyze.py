"""Run everything once and return one plain dict the report (and JSON) is built from."""
import json
from pathlib import Path

import numpy as np
import pandas as pd

from . import config, data, engine, stats
from .config import COUNTRIES, DEFENSIVE, SECTORS, UNIVERSE


def is_month_end(d):
    nxt = d + pd.offsets.BDay(1)
    return nxt.month != d.month


def board(C, sig, date, held, preview):
    acwi = C["ACWI"] if "ACWI" in C else C["SPY"]
    rows = []
    elig = sig["eligible"].loc[date, list(UNIVERSE)]
    sc = sig["score"].loc[date, list(UNIVERSE)]
    ranked = sc[elig.fillna(False).astype(bool)].sort_values(ascending=False)
    rank = {t: i + 1 for i, t in enumerate(ranked.index)}
    for t in UNIVERSE:
        if t not in C or not np.isfinite(C.at[date, t]):
            continue
        c = C[t].loc[:date]
        a = acwi.loc[:date]

        def rs(L):
            if len(c) <= L or not np.isfinite(c.iloc[-L - 1]):
                return np.nan
            return (c.iloc[-1] / c.iloc[-L - 1]) / (a.iloc[-1] / a.iloc[-L - 1]) - 1

        sma = sig["sma"].at[date, t]
        if t in held and t in preview:
            status = "hold"
        elif t in held:
            status = "sell"
        elif t in preview:
            status = "buy"
        else:
            status = ""
        rows.append({
            "ticker": t, "name": UNIVERSE[t],
            "group": "Country" if t in COUNTRIES else "Sector",
            "score": float(sc.get(t, np.nan)), "rank": rank.get(t),
            "rs3": rs(63), "rs6": rs(126), "rs12": rs(252),
            "vs_sma": c.iloc[-1] / sma - 1 if np.isfinite(sma) else np.nan,
            "r12": float(sig["r12"].at[date, t]),
            "vol": float(sig["vol"].at[date, t]),
            "trend": bool(sig["trend"].at[date, t]),
            "absmom": bool(sig["absmom"].at[date, t]),
            "eligible": bool(elig.get(t, False)),
            "status": status,
        })
    rows.sort(key=lambda r: (r["rank"] is None, r["rank"] or 0, -(r["score"] if np.isfinite(r["score"]) else -9)))
    return rows


def run_all(refresh=False, grid=True):
    frames = data.load(config.ALL_TICKERS, config.START, refresh=refresh)
    O, C, cash = data.panels(frames)
    p = config.DEFAULT
    res = engine.run(O, C, cash, p)
    nav = res["nav"]
    start = nav.index[0]
    m_dates = engine.rebalance_dates(C.index)

    def bh(t):
        s = C[t].loc[start:].dropna()
        return s / s.iloc[0]

    s_main = stats.summary(nav, cash, res["turnover"])
    spy_vol = np.log(C["SPY"].loc[start:]).diff().std() * np.sqrt(252)
    vm_w = s_main["vol"] / spy_vol
    benches = {
        "SPY": bh("SPY"),
        f"SPY at same vol ({vm_w:.0%} SPY + cash)": engine.backtest(
            O, C, cash, engine.fixed_policy({"SPY": vm_w}), m_dates, p.cost_bps, start=start)["nav"],
        "Equal-weight universe": engine.backtest(
            O, C, cash, engine.equal_weight_policy(C, list(UNIVERSE)), m_dates, p.cost_bps,
            start=start)["nav"],
    }
    summaries = {"ACRS2": s_main}
    for k, v in benches.items():
        summaries[k] = stats.summary(v, cash)
    boot = {k: stats.bootstrap_excess(nav, v) for k, v in benches.items()}

    # ACWI-era comparison (from ACWI's first full year)
    acwi_start = C["ACWI"].first_valid_index() + pd.Timedelta(days=10)
    sub = nav.loc[acwi_start:] / nav.loc[acwi_start:].iloc[0]
    acwi = C["ACWI"].loc[sub.index[0]:] / C["ACWI"].loc[sub.index[0]:].iloc[0]
    acwi_cmp = {"ACRS2": stats.summary(sub, cash), "ACWI": stats.summary(acwi, cash)}

    # sub-periods
    periods = []
    for a, b in [("2000", "2009"), ("2010", "2019"), ("2020", str(nav.index[-1].year))]:
        n = nav.loc[a:b]
        s = C["SPY"].loc[n.index[0]:n.index[-1]]
        sa, ss = stats.summary(n / n.iloc[0], cash), stats.summary(s / s.iloc[0], cash)
        periods.append({"period": f"{a}–{b}", "cagr": sa["cagr"], "spy_cagr": ss["cagr"],
                        "dd": sa["max_dd"], "spy_dd": ss["max_dd"],
                        "sharpe": sa["sharpe"], "spy_sharpe": ss["sharpe"]})

    grid_rows = []
    if grid:
        for gp in config.robustness_grid():
            r = engine.run(O, C, cash, gp)
            gs = stats.summary(r["nav"], cash, r["turnover"])
            grid_rows.append({"label": gp.label(), "cagr": gs["cagr"], "sharpe": gs["sharpe"],
                              "max_dd": gs["max_dd"], "dsr_in": stats.daily_sharpe(r["nav"], cash),
                              "is_default": gp == p})
    n_trials = trial_count()
    ex = (nav.pct_change() - cash.reindex(nav.index).fillna(0.0)).dropna()
    dsr = stats.deflated_sharpe(ex.values, [g["dsr_in"] for g in grid_rows] or [0.0], n_trials)

    # live state
    log = res["log"]
    last_date = C.index[-1]
    closed = [e for e in log if is_month_end(e["date"])]
    current = closed[-1]
    preview = log[-1] if not is_month_end(log[-1]["date"]) else current
    sig = res["strategy"].sig
    b = board(C, sig, last_date, current["picks"], preview["picks"])
    # Actual current weights after drift
    w_now = res["weights"].iloc[-1]
    w_now = {k: float(v) for k, v in w_now.items() if abs(v) > 1e-4}

    fwd = update_ledger(closed, C)
    fs = pd.Timestamp(config.FREEZE)
    fwd_nav = nav.loc[fs:]
    fwd_perf = None
    if len(fwd_nav) > 1:
        spy_f = C["SPY"].loc[fwd_nav.index]
        fwd_perf = {"days": len(fwd_nav) - 1, "acrs2": fwd_nav.iloc[-1] / fwd_nav.iloc[0] - 1,
                    "spy": spy_f.iloc[-1] / spy_f.iloc[0] - 1}

    return {
        "forward_ledger": fwd, "forward_perf": fwd_perf, "freeze": config.FREEZE,
        "as_of": last_date, "params": p, "nav": nav, "benches": benches,
        "summaries": summaries, "boot": boot, "acwi_cmp": acwi_cmp, "periods": periods,
        "grid": grid_rows, "dsr": dsr, "board": b, "current": current, "preview": preview,
        "weights_now": w_now, "weights_hist": res["weights"], "cash": cash,
        "next_rebalance_is_today": preview is current, "defensive": DEFENSIVE,
        "sectors": SECTORS, "countries": COUNTRIES,
    }


def trial_count():
    import json
    from pathlib import Path
    reg = json.loads((Path(__file__).resolve().parents[1] / "experiments.json").read_text())
    n = reg.get("untracked_prior_trials", 0)
    for t in reg["trials"]:
        n += t.get("counts_as_trials", 1)
    return n


LEDGER = Path(__file__).resolve().parents[1] / "forward_ledger.json"


def update_ledger(closed, C):
    """Append every month-end signal on/after FREEZE. Existing rows are never rewritten;
    if today's code would produce a different signal for a recorded date, that row is
    flagged, because it means the rules changed after the freeze."""
    rows = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    seen = {r["signal_date"]: r for r in rows}
    fs = pd.Timestamp(config.FREEZE)
    now = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")
    changed = False
    for e in closed:
        if e["date"] < fs:
            continue
        key = e["date"].strftime("%Y-%m-%d")
        w = {k: round(float(v), 4) for k, v in e["weights"].items()}
        if key not in seen:
            r = {"signal_date": key, "recorded_at": now, "picks": e["picks"], "weights": w}
            rows.append(r)
            seen[key] = r
            changed = True
        else:
            seen[key]["matches_current_code"] = seen[key]["picks"] == e["picks"]
    if changed:
        LEDGER.write_text(json.dumps(rows, indent=1))
    return rows
