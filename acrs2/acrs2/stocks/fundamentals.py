"""Point-in-time fundamentals from the compact SEC cache.

Rule: a fact is usable on date D only if it was *filed* on or before D. Restatements
filed later never leak back. That is what makes a fundamentals backtest honest.
"""
import math
from datetime import date, timedelta

import numpy as np

from .sec import TAGS


def _d(s):
    return date.fromisoformat(s)


PER_SHARE = {"eps", "dps"}
SHARE_COUNTS = {"shares_diluted", "shares_out"}


def _split_factor(splits, filed, asof):
    """Product of split ratios that happened after a fact was filed but by asof."""
    f = 1.0
    fd = _d(filed)
    for sd, ratio in splits:
        if fd < sd <= asof:
            f *= ratio
    return f


def _rows(facts, metric, asof):
    """Merge candidate tags by priority; per period keep the latest filing known at asof.
    Per-share values and share counts filed before a later stock split are restated
    to the post-split basis, so they match today's (split-adjusted) price."""
    splits = facts.get("_splits") or []
    adj = metric in PER_SHARE or metric in SHARE_COUNTS
    series = facts.get(metric, {})
    best = {}
    for prio, tag in enumerate(TAGS[metric]):
        rows = series.get(tag, [])
        is_dei = tag.startswith("dei:")
        acc = {}
        for start, end, val, filed, form in rows:
            if _d(filed) > asof or val is None:
                continue
            if adj and splits:
                k = _split_factor(splits, filed, asof)
                val = val / k if metric in PER_SHARE else val * k
            key = (start, end)
            if is_dei:   # multi-class cover-page counts: sum classes reported in the same filing
                k2 = (start, end, filed)
                acc[k2] = acc.get(k2, 0) + val
                continue
            cur = best.get(key)
            if cur is None or (prio < cur[2]) or (prio == cur[2] and filed > cur[1]):
                best[key] = (val, filed, prio)
        for (start, end, filed), val in acc.items():
            key = (start, end)
            cur = best.get(key)
            if cur is None or (prio < cur[2]) or (prio == cur[2] and filed > cur[1]):
                best[key] = (val, filed, prio)
    return {k: v[0] for k, v in best.items()}


def quarterly(facts, metric, asof):
    """Discrete quarterly values (oldest -> newest) as [(end_date, value)].

    Uses reported 3-month figures; fills gaps from year-to-date figures
    (Q2 = H1 - Q1, Q3 = 9M - H1, Q4 = FY - 9M), which many filers report instead.
    """
    rows = _rows(facts, metric, asof)
    q = {}
    by_start = {}
    for (start, end), val in rows.items():
        if start is None:
            continue
        s0, e0 = _d(start), _d(end)
        days = (e0 - s0).days
        if 80 <= days <= 115:          # 13-week quarters, and 16-week retail first quarters
            q[e0] = val
        for k, (lo, hi) in enumerate([(80, 115), (170, 200), (255, 290), (350, 380)], start=1):
            if lo <= days <= hi:
                by_start.setdefault(s0, {})[k] = (e0, val)

    def have(e):
        return any(abs((e - qe).days) <= 10 for qe in q)

    for s0, cum in by_start.items():
        for k in (2, 3, 4):
            if k in cum and (k - 1) in cum:
                e, v = cum[k]
                if not have(e):
                    q[e] = v - cum[k - 1][1]
        # FY with three reported quarters but no 9M figure
        if 4 in cum and 3 not in cum:
            e, v = cum[4]
            inside = [qv for qe, qv in q.items() if s0 <= qe <= e - timedelta(days=60)]
            if len(inside) == 3 and not have(e):
                q[e] = v - sum(inside)
    out = sorted(q.items())
    clean = []
    for e, v in out:
        if clean and (e - clean[-1][0]).days < 45:
            clean[-1] = (e, v)
        else:
            clean.append((e, v))
    return clean


def share_counts(facts, asof):
    """Weighted diluted share counts [(end, shares)]. Averages are not additive, so
    year-to-date figures are used as-is (shortest period wins for each end date)."""
    rows = _rows(facts, "shares_diluted", asof)
    best = {}
    for (start, end), val in rows.items():
        if start is None or not val or val <= 0:
            continue
        e0, days = _d(end), (_d(end) - _d(start)).days
        if e0 not in best or days < best[e0][0]:
            best[e0] = (days, val)
    return sorted((e, v) for e, (d, v) in best.items())


def ttm_series(facts, metric, asof):
    """Rolling 4-quarter sums [(end, ttm)] where the 4 quarters are contiguous."""
    q = quarterly(facts, metric, asof)
    out = []
    for i in range(3, len(q)):
        span = (q[i][0] - q[i - 3][0]).days
        if 250 <= span <= 300:
            out.append((q[i][0], sum(v for _, v in q[i - 3:i + 1])))
    return out


def annual(facts, metric, asof):
    rows = _rows(facts, metric, asof)
    a = sorted((_d(e), v) for (s, e), v in rows.items()
               if s is not None and 350 <= (_d(e) - _d(s)).days <= 380)
    return a


def ttm(facts, metric, asof, lag_years=0, max_stale_days=200):
    """TTM value as known at asof, optionally the TTM ending ~lag_years before the latest one."""
    s = ttm_series(facts, metric, asof)
    if not s:
        s = annual(facts, metric, asof)       # companies that only file annual figures
    if not s:
        return None, None
    last_end = s[-1][0]
    if (asof - last_end).days > max_stale_days + 365 * 0:
        if (asof - last_end).days > 500:
            return None, None
    if lag_years == 0:
        return s[-1]
    target = last_end - timedelta(days=round(365.25 * lag_years))
    cand = [(abs((e - target).days), e, v) for e, v in s]
    d, e, v = min(cand)
    return (e, v) if d <= 50 else (None, None)


def instant(facts, metric, asof, lag_years=0):
    rows = _rows(facts, metric, asof)
    pts = sorted((_d(e), v) for (s, e), v in rows.items() if s is None)
    if not pts:
        return None, None
    if lag_years == 0:
        return pts[-1]
    target = pts[-1][0] - timedelta(days=round(365.25 * lag_years))
    d, e, v = min((abs((e - target).days), e, v) for e, v in pts)
    return (e, v) if d <= 50 else (None, None)


def sue(facts, asof):
    """Standardised unexpected earnings for the latest quarter known at asof:
    (EPS_q - EPS_q-4) / stdev of the previous 8 year-over-year quarterly changes."""
    q = quarterly(facts, "eps", asof)
    if len(q) < 13:
        return None
    v = [x for _, x in q]
    d = [v[i] - v[i - 4] for i in range(4, len(v))]
    hist = d[-9:-1]
    sd = float(np.std(hist, ddof=1)) if len(hist) >= 6 else 0.0
    if sd <= 0 or (asof - q[-1][0]).days > 150:
        return None
    return d[-1] / sd


def _div(a, b):
    try:
        if a is None or b is None or b == 0 or not math.isfinite(a) or not math.isfinite(b):
            return None
        return a / b
    except TypeError:
        return None


def _cagr(now, then, years):
    if now is None or then is None or now <= 0 or then <= 0:
        return None
    return (now / then) ** (1 / years) - 1


FINANCIAL_SECTORS = {"Financials", "Real Estate"}
GROWTH_CAP = 0.50


def metrics(facts, price, asof, sector=""):
    """Every number on the stock card, as known on `asof` at `price`."""
    f = facts["facts"] if "facts" in facts else facts
    g = lambda m, lag=0: ttm(f, m, asof, lag)[1]
    gi = lambda m, lag=0: instant(f, m, asof, lag)[1]
    eps_end, eps = ttm(f, "eps", asof)
    ni_end, _ni = ttm(f, "net_income", asof)
    derived = False
    if ni_end is not None and (eps_end is None or (ni_end - eps_end).days > 120):
        # Only the weighted diluted count is trusted here: cover-page counts are per share
        # class (Visa, Berkshire) and would give a meaningless EPS.
        sh_q = share_counts(f, asof)
        sh_now = sh_q[-1][1] if sh_q and abs((sh_q[-1][0] - ni_end).days) <= 120 else None
        if sh_now:
            eps_end, eps, derived = ni_end, _ni / sh_now, True
    if eps_end is None:
        return None
    stale = (asof - eps_end).days
    if derived:
        sh_for = lambda lag: (g("net_income", lag) / (eps and _ni / eps)) if g("net_income", lag) is not None else None
        eps1, eps3 = sh_for(1), sh_for(3)
    else:
        eps1, eps3 = g("eps", 1), g("eps", 3)
    rev, rev1, rev3 = g("revenue"), g("revenue", 1), g("revenue", 3)
    ni, ni1 = g("net_income"), g("net_income", 1)
    opi = g("op_income")
    gp = g("gross_profit")
    if gp is None and rev is not None and g("cogs") is not None:
        gp = rev - g("cogs")
    gp1 = g("gross_profit", 1)
    if gp1 is None and rev1 is not None and g("cogs", 1) is not None:
        gp1 = rev1 - g("cogs", 1)
    ocf, ocf1 = g("ocf"), g("ocf", 1)
    capex = g("capex") or 0.0
    intexp = g("interest_exp")
    dps = g("dps")
    divpaid = g("dividends_paid")
    buyb = g("buybacks") or 0.0
    q_sh = share_counts(f, asof)
    shares = q_sh[-1][1] if q_sh else gi("shares_out")
    shares1 = None
    if q_sh:
        t = q_sh[-1][0] - timedelta(days=365)
        c = [(abs((e - t).days), v) for e, v in q_sh]
        dd, v = min(c)
        shares1 = v if dd <= 50 else None
    eq, eq1 = gi("equity"), gi("equity", 1)
    assets, assets1 = gi("assets"), gi("assets", 1)
    ca, cl, ca1, cl1 = gi("cur_assets"), gi("cur_liab"), gi("cur_assets", 1), gi("cur_liab", 1)
    cash = gi("cash") or 0.0
    ltd, std = gi("lt_debt") or 0.0, gi("st_debt") or 0.0
    ltd1 = gi("lt_debt", 1)
    debt = ltd + std

    mcap = price * shares if shares else None
    # Declared per-share dividends are the default. Some filers tag them inconsistently
    # across year-to-date periods (Booking), so fall back to cash paid per share when the
    # declared figure is less than half of it.
    cash_dps = divpaid / shares if divpaid and shares else None
    if cash_dps and (dps is None or dps < 0.5 * cash_dps):
        dps = cash_dps
    dy = _div(dps, price) or 0.0
    pe = _div(price, eps) if eps and eps > 0 else None
    eg3 = _cagr(eps, eps3, 3)
    eg1 = _div(eps - eps1, abs(eps1)) if eps is not None and eps1 not in (None, 0) else None
    # Lynch's own caveat: growth above ~50%/yr does not persist, and a tiny base year
    # makes the CAGR explode. Cap the growth used in PEG/PEGY (the raw CAGR is still shown).
    growth_pct = min(eg3, GROWTH_CAP) * 100 if eg3 is not None else None
    peg = _div(pe, growth_pct) if pe and growth_pct and growth_pct > 0 else None
    pegy = (_div(pe, growth_pct + dy * 100) if pe and growth_pct is not None and growth_pct + dy * 100 > 0
            else None)
    fin = sector in FINANCIAL_SECTORS
    ev = mcap + debt - cash if mcap else None
    roe = _div(ni, (eq + eq1) / 2) if eq and eq1 and eq > 0 and eq1 > 0 else (_div(ni, eq) if eq and eq > 0 else None)
    roa, roa1 = _div(ni, assets), _div(ni1, assets1)
    fcf = ocf - capex if ocf is not None else None

    # Piotroski F-score (0-9). Missing inputs score 0, and the count of usable tests is kept.
    tests = {
        "roa>0": roa is not None and roa > 0,
        "cfo>0": ocf is not None and ocf > 0,
        "roa up": roa is not None and roa1 is not None and roa > roa1,
        "cfo>ni": ocf is not None and ni is not None and ocf > ni,
        "leverage down": (ltd1 is not None and assets and assets1 and _div(ltd, assets) <= _div(ltd1, assets1)),
        "liquidity up": (ca and cl and ca1 and cl1 and ca / cl > ca1 / cl1),
        "no dilution": shares and shares1 and shares <= shares1 * 1.005,
        "margin up": gp and rev and gp1 and rev1 and gp / rev > gp1 / rev1,
        "turnover up": rev and rev1 and assets and assets1 and rev / assets > rev1 / assets1,
    }
    fscore = int(sum(bool(v) for v in tests.values()))

    return {
        "eps_period_end": eps_end.isoformat(), "stale_days": stale, "eps_derived": derived,
        "price": price, "mcap": mcap, "eps": eps,
        "pe": pe, "eps_g1": eg1, "eps_g3": eg3, "peg": peg, "pegy": pegy,
        "div_yield": dy, "earn_yield": _div(eps, price),
        "ps": _div(mcap, rev), "pb": _div(mcap, eq) if eq and eq > 0 else None,
        "ev_ebit": None if fin else (_div(ev, opi) if opi and opi > 0 else None),
        "fcf_yield": None if fin else _div(fcf, mcap),
        "rev": rev, "rev_g1": _div(rev - rev1, rev1) if rev and rev1 else None,
        "rev_g3": _cagr(rev, rev3, 3),
        "gross_margin": None if fin else _div(gp, rev), "op_margin": None if fin else _div(opi, rev),
        "net_margin": _div(ni, rev), "roe": roe, "roa": roa,
        "debt_equity": _div(debt, eq) if eq and eq > 0 else None,
        "int_cover": None if fin else (_div(opi, intexp) if intexp and intexp > 0 else None),
        "accruals": _div((ni or 0) - (ocf or 0), assets) if ocf is not None and ni is not None and assets else None,
        "sh_yield": _div((divpaid or 0) + buyb, mcap),
        "dilution": _div(shares - shares1, shares1) if shares and shares1 else None,
        "fscore": fscore, "fscore_tests": {k: bool(v) for k, v in tests.items()},
        "sue": None if derived else sue(f, asof),
        "gp_assets": None if fin else _div(gp, assets),
        "eps_hist": ([(e.isoformat(), round(v / (_ni / eps), 4)) for e, v in ttm_series(f, "net_income", asof)[-20:]]
                     if derived else [(e.isoformat(), round(v, 4)) for e, v in ttm_series(f, "eps", asof)[-20:]]),
        "rev_hist": [(e.isoformat(), v) for e, v in ttm_series(f, "revenue", asof)[-20:]],
    }
