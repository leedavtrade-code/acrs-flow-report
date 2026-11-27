"""Performance statistics, deflated Sharpe ratio and a block bootstrap."""
from statistics import NormalDist

import numpy as np
import pandas as pd

N = NormalDist()
EULER = 0.5772156649015329


def summary(nav, cash=None, turnover=None):
    r = nav.pct_change().dropna()
    c = (cash.reindex(r.index).fillna(0.0) if cash is not None else 0.0)
    ex = r - c
    years = (nav.index[-1] - nav.index[0]).days / 365.25
    cagr = nav.iloc[-1] ** (1 / years) - 1
    vol = r.std() * np.sqrt(252)
    sharpe = ex.mean() / ex.std() * np.sqrt(252) if ex.std() > 0 else np.nan
    downside = ex[ex < 0].std() * np.sqrt(252)
    dd = nav / nav.cummax() - 1
    yearly = nav.resample("YE").last().pct_change()
    yearly.iloc[0] = nav.resample("YE").last().iloc[0] / nav.iloc[0] - 1
    monthly = nav.resample("ME").last().pct_change().dropna()
    out = {
        "start": nav.index[0], "end": nav.index[-1], "years": years,
        "cagr": cagr, "vol": vol, "sharpe": sharpe,
        "sortino": ex.mean() * 252 / downside if downside > 0 else np.nan,
        "max_dd": dd.min(), "calmar": cagr / -dd.min() if dd.min() < 0 else np.nan,
        "worst_year": yearly.min(), "best_year": yearly.max(),
        "pct_pos_months": (monthly > 0).mean(),
        "yearly": yearly, "drawdown": dd,
    }
    if turnover is not None:
        out["turnover"] = turnover.sum() / years
    return out


def deflated_sharpe(returns, trial_sharpes, n_trials=None):
    """Bailey & Lopez de Prado (2014). All Sharpe ratios per period (daily), not annualised.

    trial_sharpes: daily Sharpe of every variant tried (used for their variance).
    Returns the probability that the true Sharpe exceeds the best-of-N luck threshold.
    """
    r = np.asarray(returns, dtype=float)
    r = r[np.isfinite(r)]
    T = len(r)
    sr = r.mean() / r.std(ddof=1)
    skew = ((r - r.mean()) ** 3).mean() / r.std(ddof=0) ** 3
    kurt = ((r - r.mean()) ** 4).mean() / r.std(ddof=0) ** 4
    ts = np.asarray(trial_sharpes, dtype=float)
    n = n_trials or len(ts)
    var = ts.var(ddof=1) if len(ts) > 1 else 0.0
    if n > 1:
        sr0 = np.sqrt(var) * ((1 - EULER) * N.inv_cdf(1 - 1 / n)
                              + EULER * N.inv_cdf(1 - 1 / (n * np.e)))
    else:
        sr0 = 0.0
    denom = np.sqrt(max(1e-12, 1 - skew * sr + (kurt - 1) / 4 * sr ** 2))
    z = (sr - sr0) * np.sqrt(T - 1) / denom
    return {"dsr": N.cdf(z), "sr0_annual": sr0 * np.sqrt(252), "sr_annual": sr * np.sqrt(252),
            "n_trials": n, "skew": skew, "kurt": kurt}


def bootstrap_excess(nav_a, nav_b, block=63, reps=2000, seed=7):
    """Stationary-ish block bootstrap of the annualised log-return gap a - b.

    Returns point estimate and 5/50/95 percentiles, plus P(gap > 0).
    """
    a = np.log(nav_a).diff()
    b = np.log(nav_b).diff()
    d = (a - b).dropna().values
    T = len(d)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(T / block))
    sims = np.empty(reps)
    for k in range(reps):
        starts = rng.integers(0, T - block, n_blocks)
        sample = np.concatenate([d[s:s + block] for s in starts])[:T]
        sims[k] = sample.mean() * 252
    point = d.mean() * 252
    return {"point": np.expm1(point), "p5": np.expm1(np.percentile(sims, 5)),
            "p50": np.expm1(np.percentile(sims, 50)), "p95": np.expm1(np.percentile(sims, 95)),
            "p_positive": float((sims > 0).mean())}


def daily_sharpe(nav, cash):
    r = nav.pct_change().dropna()
    ex = r - cash.reindex(r.index).fillna(0.0)
    return ex.mean() / ex.std()
