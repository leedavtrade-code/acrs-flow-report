"""Signals, selection and a next-open execution backtest.

Timing contract (the only one in the system):
  * every input is known at the close of the signal day t;
  * orders fill at the open of day t+1;
  * costs are charged on traded notional at that open.
"""
import numpy as np
import pandas as pd

from .config import DEFENSIVE, UNIVERSE, Params


# ---------------------------------------------------------------- signals ---
def signals(C, cash, p: Params):
    """Per-date, per-ticker score / eligibility / vol, all known at that close."""
    logret = np.log(C).diff()
    vol = logret.rolling(p.vol_window, min_periods=p.vol_window).std() * np.sqrt(252)
    rets = [C / C.shift(L) - 1 for L in p.lookbacks]
    mom = sum(rets) / len(rets)
    score = mom / vol
    sma = C.rolling(p.sma, min_periods=p.sma).mean()
    cash_growth = (1 + cash).cumprod()
    cash_12m = cash_growth / cash_growth.shift(252) - 1
    r12 = C / C.shift(252) - 1
    trend = C > sma
    absmom = r12.gt(cash_12m, axis=0)
    eligible = trend & absmom & score.notna() & vol.notna()
    return {"score": score, "vol": vol, "trend": trend, "absmom": absmom,
            "eligible": eligible, "sma": sma, "r12": r12}


def rebalance_dates(index, freq="M"):
    s = pd.Series(index, index=index)
    if freq == "W":
        g = s.groupby([index.isocalendar().year.values, index.isocalendar().week.values])
    else:
        g = s.groupby([index.year, index.month])
    return pd.DatetimeIndex(g.max().values)


# -------------------------------------------------------------- selection ---
def select(prev, score_row, eligible_row, k, buffer):
    """Top-k by score among eligible names, with a rank buffer for incumbents."""
    elig = score_row[eligible_row.fillna(False).astype(bool)].dropna()
    order = list(elig.sort_values(ascending=False).index)
    rank = {t: i + 1 for i, t in enumerate(order)}
    keep = sorted((h for h in prev if h in rank and rank[h] <= k + buffer), key=rank.get)[:k]
    for t in order:
        if len(keep) >= k:
            break
        if t not in keep:
            keep.append(t)
    return keep, rank


def target_weights(picks, vol_row, k, target_vol, defensive_ok):
    """Each slot is 1/k of capital, scaled down if the name is more volatile than
    target_vol. Unused capital goes to Treasuries if their trend is up, else cash."""
    w = {}
    for t in picks:
        v = vol_row.get(t, np.nan)
        scale = 1.0 if not np.isfinite(v) or v <= 0 else min(1.0, target_vol / v)
        w[t] = scale / k
    left = 1.0 - sum(w.values())
    if left > 1e-9 and defensive_ok:
        w[DEFENSIVE] = w.get(DEFENSIVE, 0.0) + left
    return w


class Strategy:
    """Callable used by the backtester at each signal date."""

    def __init__(self, C, cash, p: Params, universe=None):
        self.p = p
        self.universe = [t for t in (universe or UNIVERSE) if t in C.columns]
        self.sig = signals(C, cash, p)
        d = signals(C[[DEFENSIVE]], cash, Params(sma=200)) if DEFENSIVE in C else None
        self.def_ok = d["trend"][DEFENSIVE] & d["absmom"][DEFENSIVE] if d else None
        self.holdings = []
        self.log = []

    def __call__(self, date):
        s, p = self.sig, self.p
        u = self.universe
        picks, rank = select(self.holdings, s["score"].loc[date, u],
                             s["eligible"].loc[date, u], p.top_k, p.buffer)
        ok = bool(self.def_ok.loc[date]) if self.def_ok is not None else False
        w = target_weights(picks, s["vol"].loc[date], p.top_k, p.target_vol, ok)
        self.log.append({"date": date, "picks": picks, "weights": w,
                         "n_eligible": len(rank)})
        self.holdings = picks
        return w


# ------------------------------------------------------------- backtester ---
def backtest(O, C, cash, policy, signal_dates, cost_bps=10.0, start=None):
    """Simulate a weight policy. Returns daily NAV, daily weights and turnover."""
    idx = C.index
    cols = list(C.columns)
    pos = {c: i for i, c in enumerate(cols)}
    Ca, Oa = C.values, O.values
    cr = cash.reindex(idx).fillna(0.0).values
    sig = set(pd.DatetimeIndex(signal_dates))
    if start is not None:
        sig = {d for d in sig if d >= pd.Timestamp(start)}
    pending = None
    v = np.zeros(len(cols))       # dollars per asset at the last mark
    cash_v = 1.0
    nav = np.full(len(idx), np.nan)
    turnover = np.zeros(len(idx))
    W = np.zeros((len(idx), len(cols)))
    started = False
    for i, d in enumerate(idx):
        if i > 0:
            c_prev = Ca[i - 1]
            cash_v *= 1 + cr[i]
            if pending is not None:
                g = np.where(np.isfinite(Oa[i]) & np.isfinite(c_prev) & (c_prev > 0),
                             Oa[i] / c_prev, 1.0)
                v *= g
                total = v.sum() + cash_v
                tgt = np.zeros(len(cols))
                for t, w in pending.items():
                    if t in pos and np.isfinite(Oa[i][pos[t]]):
                        tgt[pos[t]] = w
                new_v = tgt * total
                traded = np.abs(new_v - v).sum()
                cost = traded * cost_bps / 1e4
                turnover[i] = traded / total
                v = new_v
                cash_v = total - v.sum() - cost
                g = np.where(np.isfinite(Ca[i]) & np.isfinite(Oa[i]) & (Oa[i] > 0),
                             Ca[i] / Oa[i], 1.0)
                v *= g
                pending = None
            else:
                g = np.where(np.isfinite(Ca[i]) & np.isfinite(c_prev) & (c_prev > 0),
                             Ca[i] / c_prev, 1.0)
                v *= g
        total = v.sum() + cash_v
        if started:
            nav[i] = total
            W[i] = v / total
        if d in sig:
            pending = policy(d)
            if not started:
                started = True
                nav[i] = total
    nav = pd.Series(nav, index=idx).dropna()
    nav = nav / nav.iloc[0]
    W = pd.DataFrame(W, index=idx, columns=cols).loc[nav.index]
    return {"nav": nav, "weights": W, "turnover": pd.Series(turnover, index=idx).loc[nav.index]}


# -------------------------------------------------------- simple policies ---
def fixed_policy(weights):
    return lambda d: dict(weights)


def equal_weight_policy(C, universe):
    def f(d):
        avail = [t for t in universe if t in C.columns and np.isfinite(C.at[d, t])
                 and C[t].loc[:d].notna().sum() > 252]
        return {t: 1.0 / len(avail) for t in avail} if avail else {}
    return f


def run(O, C, cash, p: Params, start=None):
    strat = Strategy(C, cash, p)
    dates = rebalance_dates(C.index, p.rebalance)
    first = strat.sig["eligible"][strat.universe].any(axis=1)
    first = first[first].index.min()
    start = max(pd.Timestamp(start), first) if start else first
    res = backtest(O, C, cash, strat, dates, p.cost_bps, start=start)
    res["log"] = strat.log
    res["strategy"] = strat
    return res
