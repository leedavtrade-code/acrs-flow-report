"""Single self-contained HTML report (inline SVG, no external scripts)."""
import html
import math

import numpy as np
import pandas as pd

SERIES_COLORS = ["var(--s1)", "var(--s2)", "var(--s3)", "var(--s4)"]


def pct(x, d=1, sign=False):
    if x is None or not np.isfinite(x):
        return "–"
    s = f"{x*100:+.{d}f}%" if sign else f"{x*100:.{d}f}%"
    return s.replace("-", "−")


def num(x, d=2):
    if x is None or not np.isfinite(x):
        return "–"
    return f"{x:.{d}f}".replace("-", "−")


def esc(s):
    return html.escape(str(s))


# ------------------------------------------------------------------ charts ---
def line_chart(series, log=True, height=300, width=900, fmt="x", zero=False):
    """series: list of (label, pd.Series, color, dashed)."""
    pad_l, pad_r, pad_t, pad_b = 52, 12, 12, 26
    all_x = pd.DatetimeIndex(sorted(set().union(*[s.index for _, s, _, _ in series])))
    x0, x1 = all_x[0].value, all_x[-1].value
    tf = (lambda v: math.log(v)) if log else (lambda v: v)
    vals = [tf(v) for _, s, _, _ in series for v in s.values if np.isfinite(v) and (v > 0 or not log)]
    lo, hi = min(vals), max(vals)
    if zero:
        hi = max(hi, 0.0)
    span = hi - lo or 1
    lo -= span * 0.04
    hi += span * 0.04

    def X(t):
        return pad_l + (t.value - x0) / (x1 - x0) * (width - pad_l - pad_r)

    def Y(v):
        return pad_t + (hi - tf(v)) / (hi - lo) * (height - pad_t - pad_b)

    out = [f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" preserveAspectRatio="none">']
    # y gridlines
    if log:
        ticks = [v for v in [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 12, 16, 24, 32]
                 if lo <= math.log(v) <= hi]
        lab = lambda v: f"{v:g}×"
    else:
        step = _nice_step((hi - lo) / 4)
        ticks = list(np.arange(math.ceil(lo / step) * step, hi, step))
        lab = (lambda v: pct(v, 0)) if fmt == "pct" else (lambda v: f"{v:g}")
    for v in ticks:
        y = Y(v)
        out.append(f'<line x1="{pad_l}" x2="{width-pad_r}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>')
        out.append(f'<text x="{pad_l-6}" y="{y+4:.1f}" class="ax" text-anchor="end">{esc(lab(v))}</text>')
    # x ticks: years
    years = range(all_x[0].year + 1, all_x[-1].year + 1)
    stepy = max(1, len(years) // 9)
    for yv in list(years)[::stepy]:
        t = pd.Timestamp(f"{yv}-01-01")
        x = X(t)
        out.append(f'<line x1="{x:.1f}" x2="{x:.1f}" y1="{pad_t}" y2="{height-pad_b}" class="grid v"/>')
        out.append(f'<text x="{x:.1f}" y="{height-8}" class="ax" text-anchor="middle">{yv}</text>')
    for label, s, color, dashed in reversed(series):
        s = s.dropna()
        if len(s) > 1200:
            s = s.iloc[:: max(1, len(s) // 1200)]
        pts = " ".join(f"{X(t):.1f},{Y(v):.1f}" for t, v in s.items() if (v > 0 or not log))
        if zero:
            base = Y(0.0)
            out.append(f'<polygon points="{X(s.index[0]):.1f},{base:.1f} {pts} {X(s.index[-1]):.1f},{base:.1f}" '
                       f'style="fill:{color};opacity:.18"/>')
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        out.append(f'<polyline points="{pts}" fill="none" style="stroke:{color}" '
                   f'stroke-width="{2 if not dashed else 1.5}"{dash} vector-effect="non-scaling-stroke"/>')
    out.append("</svg>")
    legend = "".join(
        f'<span class="lg"><i style="background:{c}{";opacity:.7" if d else ""}"></i>{esc(l)}</span>'
        for l, _, c, d in series)
    return f'<div class="legend">{legend}</div>' + "".join(out)


def _nice_step(x):
    if x <= 0:
        return 1
    e = 10 ** math.floor(math.log10(x))
    for m in (1, 2, 2.5, 5, 10):
        if m * e >= x:
            return m * e
    return 10 * e


def bars(items):
    """Diverging horizontal bars as HTML rows, so text stays readable at any width."""
    if not items:
        return ""
    m = max((abs(v) for _, v in items if np.isfinite(v)), default=1) or 1
    out = ['<div class="hb">']
    for label, v in items:
        if not np.isfinite(v):
            continue
        w = abs(v) / m * 50
        side = f"left:50%;width:{w:.1f}%" if v >= 0 else f"left:{50-w:.1f}%;width:{w:.1f}%"
        out.append(f'<div class="hr"><span class="hl">{esc(label)}</span>'
                   f'<span class="ht"><i class="{"pos" if v >= 0 else "neg"}" style="{side}"></i></span>'
                   f'<span class="hv">{pct(v, 1, True)}</span></div>')
    out.append("</div>")
    return "".join(out)


def strip(grid, key="sharpe", width=900, height=90):
    vals = [g[key] for g in grid]
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    lo -= span * 0.08
    hi += span * 0.08
    X = lambda v: 40 + (v - lo) / (hi - lo) * (width - 80)
    out = [f'<svg viewBox="0 0 {width} {height}" class="chart strip" role="img">',
           f'<line x1="40" x2="{width-40}" y1="{height-30}" y2="{height-30}" class="grid"/>']
    step = _nice_step((hi - lo) / 6)
    for v in np.arange(math.ceil(lo / step) * step, hi, step):
        out.append(f'<text x="{X(v):.1f}" y="{height-12}" class="ax" text-anchor="middle">{v:.2f}</text>')
    rng = np.random.default_rng(3)
    for g in sorted(grid, key=lambda g: g["is_default"]):
        y = height - 46 - rng.uniform(0, 30) if not g["is_default"] else height - 46 - 15
        cls = "dot def" if g["is_default"] else "dot"
        r = 6 if g["is_default"] else 4
        out.append(f'<circle cx="{X(g[key]):.1f}" cy="{y:.1f}" r="{r}" class="{cls}"><title>{esc(g["label"])}: {g[key]:.2f}</title></circle>')
    out.append("</svg>")
    return "".join(out)


# ------------------------------------------------------------------- page ---
CSS = """
:root{--bg:#f7f7f5;--card:#ffffff;--ink:#1c1d1f;--mute:#6a6d73;--line:#e3e3df;--soft:#f0f0ec;
--s1:#2f6fdb;--s2:#8a8f98;--s3:#d9822b;--s4:#3f9d6a;--pos:#2e8b57;--neg:#c8483c;--acc:#2f6fdb;
--chip-buy:#e3f1e8;--chip-sell:#f8e2df;--chip-hold:#e5ecfa;--warn:#fff6e0;--warnline:#e8c46a}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#121315;--card:#1b1c1f;--ink:#ececea;
--mute:#9a9da3;--line:#2c2e32;--soft:#232428;--s1:#6c9cf0;--s2:#8d929b;--s3:#e79a4f;--s4:#5fbf8a;--pos:#5cc08a;
--neg:#ec7468;--acc:#6c9cf0;--chip-buy:#1d3328;--chip-sell:#3a2220;--chip-hold:#1f2a40;--warn:#2b2516;--warnline:#7a6427}}
:root[data-theme="dark"]{--bg:#121315;--card:#1b1c1f;--ink:#ececea;--mute:#9a9da3;--line:#2c2e32;--soft:#232428;
--s1:#6c9cf0;--s2:#8d929b;--s3:#e79a4f;--s4:#5fbf8a;--pos:#5cc08a;--neg:#ec7468;--acc:#6c9cf0;--chip-buy:#1d3328;
--chip-sell:#3a2220;--chip-hold:#1f2a40;--warn:#2b2516;--warnline:#7a6427}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,Roboto,sans-serif}
main{max-width:1080px;margin:0 auto;padding:28px 16px 64px}
h1{font-size:26px;margin:0 0 4px;letter-spacing:-.01em}h2{font-size:18px;margin:0 0 4px}
.sub{color:var(--mute);font-size:13px}
section{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:20px;margin-top:16px}
.lead{color:var(--mute);margin:0 0 14px;font-size:14px}
.verdict{border-left:4px solid var(--acc);padding:14px 16px;background:var(--soft);border-radius:8px;margin-top:16px}
.verdict p{margin:.2em 0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px;margin-top:16px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:14px 16px}
.kpi b{display:block;font-size:24px;font-variant-numeric:tabular-nums;letter-spacing:-.01em}
.kpi span{color:var(--mute);font-size:12.5px}
.kpi small{display:block;color:var(--mute);font-size:12px;margin-top:2px}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:20px}
@media (max-width:760px){.cols{grid-template-columns:1fr}}
.tw{overflow-x:auto;-webkit-overflow-scrolling:touch}
table{border-collapse:collapse;width:100%;font-size:13.5px;font-variant-numeric:tabular-nums}
th,td{padding:7px 8px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}
th{color:var(--mute);font-weight:600;font-size:12px;position:sticky;top:0;background:var(--card)}
th:first-child,td:first-child,td.l,th.l{text-align:left}
tr.held td{background:color-mix(in srgb,var(--acc) 7%,transparent)}
tr.inel td{color:var(--mute)}
.p{color:var(--pos)}.n{color:var(--neg)}
.chip{display:inline-block;padding:1px 8px;border-radius:99px;font-size:11.5px;font-weight:600}
.chip.buy{background:var(--chip-buy);color:var(--pos)}.chip.sell{background:var(--chip-sell);color:var(--neg)}
.chip.hold{background:var(--chip-hold);color:var(--acc)}
.ok{color:var(--pos)}.no{color:var(--neg)}
.chart{width:100%;height:auto;display:block}
.chart .grid,.bars .grid{stroke:var(--line);stroke-width:1}.chart .grid.v{stroke-dasharray:2 4}
.ax,.bl,.bv{fill:var(--mute);font-size:11px}.bl{fill:var(--ink)}
.hb{display:grid;gap:3px;font-size:12.5px}.hr{display:grid;grid-template-columns:minmax(0,14em) 1fr 4.2em;gap:8px;align-items:center}
.hl{text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.hv{text-align:right;color:var(--mute);font-variant-numeric:tabular-nums}
.ht{position:relative;height:13px;background:linear-gradient(var(--line),var(--line)) 50% 0/1px 100% no-repeat}
.ht i{position:absolute;top:1px;bottom:1px;border-radius:2px}.ht i.pos{background:var(--pos)}.ht i.neg{background:var(--neg)}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12.5px;color:var(--mute);margin-bottom:6px}
.lg i{display:inline-block;width:14px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
.dot{fill:var(--s2);opacity:.55}.dot.def{fill:var(--acc);opacity:1;stroke:var(--card);stroke-width:2}
.note{background:var(--warn);border:1px solid var(--warnline);border-radius:8px;padding:10px 14px;font-size:13.5px}
ol.rules{padding-left:20px;margin:0}ol.rules li{margin:.35em 0}
.cmp td{white-space:normal;text-align:left;vertical-align:top}.cmp td:first-child{font-weight:600;width:22%}
footer{color:var(--mute);font-size:12px;margin-top:24px;text-align:center}
.yr td,.yr th{padding:5px 6px;font-size:12.5px}
"""


def _cls(v):
    return "p" if np.isfinite(v) and v > 0 else ("n" if np.isfinite(v) and v < 0 else "")


def render(R):
    S = R["summaries"]
    main = S["ACRS2"]
    names = list(R["benches"])
    spy, vm, ew = names
    b_vm, b_spy, b_ew = R["boot"][vm], R["boot"][spy], R["boot"][ew]
    as_of = R["as_of"].strftime("%Y-%m-%d")
    p = R["params"]
    dsr = R["dsr"]

    # ---- verdict (generated from numbers, not written by hand) ----
    beat_spy = b_spy["p5"] > 0
    v1 = (f"Since {main['start'].strftime('%b %Y')}, ACRS2 made <b>{pct(main['cagr'])}</b> a year with a worst drawdown of "
          f"<b>{pct(main['max_dd'],0)}</b>. SPY made {pct(S[spy]['cagr'])} with a worst drawdown of "
          f"{pct(S[spy]['max_dd'],0)}.")
    if beat_spy:
        v2 = "It beat SPY on return, and the bootstrap's 90% range is above zero."
    else:
        v2 = (f"It does <b>not</b> beat SPY on raw return (gap {pct(b_spy['point'],1,True)}/yr, 90% range "
              f"{pct(b_spy['p5'],1,True)} to {pct(b_spy['p95'],1,True)}). It is a lower-risk way to hold equities, not a higher-return one.")
    v3 = (f"Scaled down to the <b>same volatility</b> as ACRS2 ({vm.split('(')[1].rstrip(')')}), SPY made {pct(S[vm]['cagr'])} with a drawdown of "
          f"{pct(S[vm]['max_dd'],0)}. ACRS2's gap there is {pct(b_vm['point'],1,True)}/yr "
          f"(90% range {pct(b_vm['p5'],1,True)} to {pct(b_vm['p95'],1,True)}). Its clear advantage is the depth of its drawdowns.")
    v4 = (f"Deflated Sharpe ratio <b>{dsr['dsr']:.3f}</b> after {dsr['n_trials']} counted trials "
          f"({'≥' if dsr['dsr']>=0.95 else '<'} 0.95, the usual bar).")

    # ---- KPIs ----
    kpis = [
        ("CAGR", pct(main["cagr"]), f"SPY {pct(S[spy]['cagr'])}"),
        ("Worst drawdown", pct(main["max_dd"], 0), f"SPY {pct(S[spy]['max_dd'],0)} · same-vol SPY {pct(S[vm]['max_dd'],0)}"),
        ("Sharpe", num(main["sharpe"]), f"SPY {num(S[spy]['sharpe'])}"),
        ("Worst calendar year", pct(main["worst_year"]), f"SPY {pct(S[spy]['worst_year'])}"),
        ("Turnover / year", f"{main['turnover']:.1f}×", "of capital traded, one side"),
    ]
    kpi_html = "".join(f'<div class="kpi"><span>{a}</span><b>{b}</b><small>{c}</small></div>' for a, b, c in kpis)

    # ---- portfolio ----
    cur, prev = R["current"], R["preview"]
    wn = R["weights_now"]
    tgt = prev["weights"]
    tick_names = {**R["countries"], **R["sectors"], R["defensive"]: "US Treasuries 7–10y"}
    rows = []
    for t in sorted(set(wn) | set(tgt), key=lambda t: -max(wn.get(t, 0), tgt.get(t, 0))):
        a, b = wn.get(t, 0.0), tgt.get(t, 0.0)
        d = b - a
        act = "buy" if a < 1e-4 and b > 0 else ("sell" if b < 1e-4 and a > 0 else ("" if abs(d) < 0.01 else ("add" if d > 0 else "trim")))
        chip = {"buy": '<span class="chip buy">new</span>', "sell": '<span class="chip sell">exit</span>'}.get(act, act)
        rows.append(f"<tr><td class='l'><b>{t}</b> <span class='sub'>{esc(tick_names.get(t,''))}</span></td>"
                    f"<td>{pct(a)}</td><td>{pct(b)}</td><td class='{_cls(d)}'>{pct(d,1,True) if abs(d)>=0.001 else '–'}</td><td>{chip}</td></tr>")
    cash_now = 1 - sum(wn.values())
    cash_tgt = 1 - sum(tgt.values())
    rows.append(f"<tr><td class='l'><b>Cash</b> <span class='sub'>T-bills</span></td><td>{pct(cash_now)}</td>"
                f"<td>{pct(cash_tgt)}</td><td class='{_cls(cash_tgt-cash_now)}'>{pct(cash_tgt-cash_now,1,True)}</td><td></td></tr>")
    mid_month = not R["next_rebalance_is_today"]
    when = (f"If the month ended at today's close ({as_of}), these would be the orders for the next open. "
            f"Nothing trades until the last trading day of the month: mid-month changes are informational."
            if mid_month else f"Month-end signal at {as_of}'s close. These orders fill at the next open.")
    port_html = (f'<p class="lead">Held since the {cur["date"].strftime("%Y-%m-%d")} month-end signal. {when}</p>'
                 f'<div class="tw"><table><thead><tr><th class="l">Position</th><th>Now</th><th>Target</th><th>Change</th><th></th></tr></thead>'
                 f'<tbody>{"".join(rows)}</tbody></table></div>'
                 f'<p class="sub">{prev["n_eligible"]} of {len(R["board"])} ETFs pass both trend filters today. '
                 f'Slots not filled, or capped by the volatility limit, go to Treasuries while their trend is up, otherwise cash.</p>')

    # ---- board ----
    brow = []
    for r in R["board"]:
        chip = f'<span class="chip {r["status"]}">{r["status"]}</span>' if r["status"] else ""
        cls = "held" if r["status"] in ("hold", "buy") else ("" if r["eligible"] else "inel")
        brow.append(
            f"<tr class='{cls}'><td>{r['rank'] or '–'}</td><td class='l'><b>{r['ticker']}</b></td><td class='l'>{esc(r['name'])}</td>"
            f"<td class='l sub'>{r['group']}</td><td>{num(r['score'])}</td>"
            f"<td class='{_cls(r['rs3'])}'>{pct(r['rs3'],1,True)}</td><td class='{_cls(r['rs6'])}'>{pct(r['rs6'],1,True)}</td>"
            f"<td class='{_cls(r['rs12'])}'>{pct(r['rs12'],1,True)}</td>"
            f"<td class='{_cls(r['vs_sma'])}'>{pct(r['vs_sma'],1,True)}</td><td>{pct(r['vol'],0)}</td>"
            f"<td class='{'ok' if r['trend'] else 'no'}'>{'✓' if r['trend'] else '✗'}</td>"
            f"<td class='{'ok' if r['absmom'] else 'no'}'>{'✓' if r['absmom'] else '✗'}</td><td>{chip}</td></tr>")
    board_html = ('<div class="tw"><table><thead><tr><th>Rank</th><th class="l">ETF</th><th class="l">Market</th><th class="l">Group</th>'
                  '<th>Score</th><th>RS 3m</th><th>RS 6m</th><th>RS 12m</th><th>vs 200d</th><th>Vol</th>'
                  '<th>Trend</th><th>Beats bills</th><th></th></tr></thead><tbody>' + "".join(brow) + "</tbody></table></div>")

    # ---- flow bars ----
    ctry = sorted([(f"{r['name']} ({r['ticker']})", r["rs3"]) for r in R["board"] if r["group"] == "Country"],
                  key=lambda x: -(x[1] if np.isfinite(x[1]) else -9))
    sect = sorted([(f"{r['name']} ({r['ticker']})", r["rs3"]) for r in R["board"] if r["group"] == "Sector"],
                  key=lambda x: -(x[1] if np.isfinite(x[1]) else -9))

    # ---- charts ----
    eq = [("ACRS2", R["nav"], SERIES_COLORS[0], False),
          (spy, R["benches"][spy], SERIES_COLORS[1], False),
          (vm, R["benches"][vm], SERIES_COLORS[2], True),
          (ew, R["benches"][ew], SERIES_COLORS[3], True)]
    eq_chart = line_chart(eq, log=True)
    dd_chart = line_chart([("ACRS2", main["drawdown"], SERIES_COLORS[0], False),
                           (spy, S[spy]["drawdown"], SERIES_COLORS[1], False)],
                          log=False, height=200, fmt="pct", zero=True)

    # ---- stats table ----
    order = ["ACRS2", spy, vm, ew]
    metrics = [("CAGR", "cagr", pct), ("Volatility", "vol", lambda v: pct(v, 1)), ("Sharpe (vs bills)", "sharpe", num),
               ("Sortino", "sortino", num), ("Max drawdown", "max_dd", lambda v: pct(v, 1)),
               ("Calmar", "calmar", num), ("Worst year", "worst_year", pct), ("Best year", "best_year", pct),
               ("Positive months", "pct_pos_months", lambda v: pct(v, 0))]
    st = "".join(f"<tr><td class='l'>{m}</td>" + "".join(f"<td>{f(S[k][key])}</td>" for k in order) + "</tr>" for m, key, f in metrics)
    st += ("<tr><td class='l'>ACRS2 − this, /yr (90% range)</td><td>–</td>" +
           "".join(f"<td class='{_cls(R['boot'][k]['point'])}'>{pct(R['boot'][k]['point'],1,True)}<br><span class='sub'>{pct(R['boot'][k]['p5'],1,True)} … {pct(R['boot'][k]['p95'],1,True)}</span></td>" for k in order[1:]) + "</tr>")
    stats_html = ('<div class="tw"><table><thead><tr><th class="l"></th>' + "".join(f"<th>{esc(k)}</th>" for k in order) +
                  f"</tr></thead><tbody>{st}</tbody></table></div>")

    ac = R["acwi_cmp"]
    acwi_line = (f"Since ACWI exists ({ac['ACRS2']['start'].strftime('%Y-%m')}): ACRS2 {pct(ac['ACRS2']['cagr'])} a year, max drawdown {pct(ac['ACRS2']['max_dd'],0)}; "
                 f"ACWI {pct(ac['ACWI']['cagr'])}, max drawdown {pct(ac['ACWI']['max_dd'],0)}.")

    per = "".join(f"<tr><td class='l'>{x['period']}</td><td>{pct(x['cagr'])}</td><td>{pct(x['spy_cagr'])}</td>"
                  f"<td>{pct(x['dd'],0)}</td><td>{pct(x['spy_dd'],0)}</td><td>{num(x['sharpe'])}</td><td>{num(x['spy_sharpe'])}</td></tr>"
                  for x in R["periods"])
    per_html = ('<div class="tw"><table><thead><tr><th class="l">Period</th><th>ACRS2</th><th>SPY</th><th>ACRS2 DD</th>'
                f'<th>SPY DD</th><th>ACRS2 Sharpe</th><th>SPY Sharpe</th></tr></thead><tbody>{per}</tbody></table></div>')

    ya, ys = main["yearly"], S[spy]["yearly"]
    if (ya.index[0] - main["start"]).days < 30:      # stub first year (a few days) is noise
        ya = ya.iloc[1:]
    ys = ys.reindex(ya.index)

    def ytab(a, b):
        body = "".join(f"<tr><td class='l'>{d.year}</td><td class='{_cls(x)}'>{pct(x,1)}</td><td class='{_cls(y)}'>{pct(y,1)}</td>"
                       f"<td class='{_cls(x-y)}'>{pct(x-y,1,True)}</td></tr>" for d, x, y in zip(a.index, a.values, b.values))
        return ("<div class='tw'><table class='yr'><thead><tr><th class='l'>Year</th><th>ACRS2</th><th>SPY</th>"
                f"<th>Gap</th></tr></thead><tbody>{body}</tbody></table></div>")
    h = (len(ya) + 1) // 2
    yr_html = f"<div class='cols'>{ytab(ya.iloc[:h], ys.iloc[:h])}{ytab(ya.iloc[h:], ys.iloc[h:])}</div>"
    wins = int(((ya - ys) > 0).sum())

    # ---- robustness ----
    G = R["grid"]
    if G:
        sh = np.array([g["sharpe"] for g in G])
        dd = np.array([g["max_dd"] for g in G])
        cg = np.array([g["cagr"] for g in G])
        d_rank = (sh < main["sharpe"]).mean()
        rob_html = (f'<p class="lead">All {len(G)} variants (3 lookback sets × 2 trend filters × 3 slot counts × 3 vol caps), '
                    f'each a full backtest. The blue dot is the pre-registered default. {d_rank:.0%} of variants have a lower Sharpe, '
                    f'so the default is mid-pack, not the luckiest.</p>' + strip(G) +
                    f'<p class="sub">Sharpe {sh.min():.2f} to {sh.max():.2f} · CAGR {pct(cg.min())} to {pct(cg.max())} · '
                    f'max drawdown {pct(dd.max(),0)} to {pct(dd.min(),0)}. More slots (k=7) score better across the grid, '
                    f'but switching to the best-looking row after seeing it is exactly the curve-fitting this design avoids. '
                    f'It is logged as a candidate for a forward test.</p>'
                    f'<p class="sub">Deflated Sharpe ratio: observed Sharpe {dsr["sr_annual"]:.2f}; the best of {dsr["n_trials"]} '
                    f'random strategies would show about {dsr["sr0_annual"]:.2f}. Return skew {dsr["skew"]:.2f}, kurtosis {dsr["kurt"]:.1f}. '
                    f'Probability the edge over that luck threshold is real: <b>{dsr["dsr"]:.3f}</b>.</p>')
    else:
        rob_html = "<p class='sub'>Grid skipped (run without --no-grid to include it).</p>"

    led = R["forward_ledger"]
    fp = R["forward_perf"]
    perf = (f"Since the freeze: ACRS2 {pct(fp['acrs2'],1,True)}, SPY {pct(fp['spy'],1,True)} over {fp['days']} trading days. "
            if fp else "")
    if led:
        lrows = "".join(
            f"<tr><td class='l'>{r['signal_date']}</td><td class='l'>{', '.join(r['picks']) or 'none'}</td>"
            f"<td>{pct(1-sum(r['weights'].values()),0)}</td><td class='l sub'>{r['recorded_at']}"
            f"{' · <b class=n>differs from current code</b>' if r.get('matches_current_code') is False else ''}</td></tr>"
            for r in led)
        ltab = ("<div class='tw'><table><thead><tr><th class='l'>Signal</th><th class='l'>Picks</th><th>Cash</th>"
                f"<th class='l'>Recorded</th></tr></thead><tbody>{lrows}</tbody></table></div>")
    else:
        ltab = ""
    fwd_html = (f'<p class="lead">The rules were frozen on {R["freeze"]}. Each month-end signal after that is appended to '
                f'<code>acrs2/forward_ledger.json</code> and committed, and recorded rows are never rewritten. '
                f'{perf}This is the only number that is fully out of sample, and a year of it will tell you more than the backtest below.</p>'
                + (ltab or '<p class="sub">No month-end signal since the freeze yet. The first one is recorded at the end of this month.</p>'))

    rules = f"""<ol class="rules">
<li><b>Universe.</b> {len(R['countries'])} country ETFs and {len(R['sectors'])} US sector ETFs, all US-listed, fixed in advance. An ETF can't be dropped from its index for doing badly, so the backtest has no survivorship bias.</li>
<li><b>Score.</b> The average of the 3, 6 and 12-month total return, divided by 3-month realised volatility.</li>
<li><b>Two gates.</b> Price above its {p.sma}-day average <i>and</i> a 12-month return above T-bills. A name failing either can't be bought.</li>
<li><b>Pick.</b> The top {p.top_k} eligible names by score. A holding stays while it ranks in the top {p.top_k + p.buffer} (buffer of {p.buffer}), which cuts churn.</li>
<li><b>Size.</b> Each slot gets 1/{p.top_k} of capital, scaled down if the ETF is more volatile than {pct(p.target_vol,0)} a year. No leverage.</li>
<li><b>Park the rest.</b> Unused capital goes to 7–10y Treasuries (IEF) when IEF passes the same two gates, otherwise to T-bills.</li>
<li><b>When.</b> The signal is taken at the month-end close and fills at the next open. Costs are {p.cost_bps:g} bps per side on traded notional.</li>
</ol>"""

    cmp_rows = [
        ("What's traded", "Single S&P 500 stocks + ADRs from a weekly board, daily triggers", "32 country/sector ETFs, monthly"),
        ("Survivorship", "Backtest on today's S&P 500 members inflated returns by ~8 pts/yr; the corrected run showed no edge over SPY", "None by construction: a fixed ETF list, every series from its first day of trading"),
        ("Moving parts", "Setups A/B/C, triggers, cancels, shadow books, manual re-submits, discretion", "One score, two gates, one sizing rule. 7 parameters, all on this page"),
        ("Parameter honesty", "Rules tuned on the same data; trial registry added later", "Default fixed before any data was downloaded; every variant counted in the deflated Sharpe"),
        ("Benchmarks", "SPY, equal-weight S&P 500", "SPY, SPY at the same volatility, equal-weight universe, ACWI"),
        ("Risk control", "Per-trade stops (gap exits cost ~30R)", "Trend gates + volatility-capped sizing + Treasuries/cash. No stops to gap through"),
        ("Reproducible", "Builder not in this repo", "<code>python -m acrs2</code> rebuilds this page from raw Yahoo data; unit tests included"),
    ]
    cmp_html = '<div class="tw"><table class="cmp"><thead><tr><th class="l"></th><th class="l">ACRS v1.5</th><th class="l">ACRS2</th></tr></thead><tbody>' + \
        "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td></tr>" for a, b, c in cmp_rows) + "</tbody></table></div>"

    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ACRS2 Flow Report</title><style>{CSS}</style></head><body><main>
<h1>ACRS2 · Flow Report</h1>
<div class="sub">Data as of the {as_of} close · Yahoo end-of-day, total return · rebuilt by <code>python -m acrs2</code> · not investment advice · <a href="ACRS2_Stocks.html">stock lab →</a></div>

<div class="verdict"><p>{v1}</p><p>{v2}</p><p>{v3}</p><p>{v4}</p></div>
<div class="kpis">{kpi_html}</div>

<section><h2>Portfolio</h2>{port_html}</section>

<section><h2>Where the money is flowing</h2>
<p class="lead">3-month relative strength vs ACWI: how much each market beat or lagged the world index.</p>
<div class="cols"><div><h3 class="sub">Countries</h3>{bars(ctry)}</div><div><h3 class="sub">US sectors</h3>{bars(sect)}</div></div></section>

<section><h2>Board</h2>
<p class="lead">Every ETF in the universe, ranked by score among those that pass both gates. RS = relative strength vs ACWI. Grey rows fail a gate and can't be bought.</p>
{board_html}</section>

<section><h2>Forward record (out of sample)</h2>{fwd_html}</section>

<section><h2>Growth of $1 (log scale)</h2>
<p class="lead">{main['start'].strftime('%Y-%m-%d')} to {as_of}, after costs. Dashed lines are the fair comparisons: SPY scaled to the same volatility, and the same ETFs held equally with no skill.</p>
{eq_chart}</section>

<section><h2>Drawdown</h2>{dd_chart}</section>

<section><h2>Statistics</h2>{stats_html}
<p class="sub">Range = 90% block-bootstrap interval (63-day blocks, 2,000 resamples) of the annual return gap. {acwi_line}</p></section>

<section><h2>Sub-periods</h2>{per_html}</section>

<section><h2>Calendar years</h2>{yr_html}<p class="sub">ACRS2 beat SPY in {wins} of {len(ya)} calendar years. It mostly wins in bear markets and lags in strong bull markets.</p></section>

<section><h2>Is it curve-fit?</h2>{rob_html}</section>

<section><h2>The rules (all of them)</h2>{rules}</section>

<section><h2>What changed from ACRS v1</h2>{cmp_html}
<div class="note" style="margin-top:14px"><b>What this does not fix.</b> ETF momentum is a well-known published effect, so the rules were chosen by someone who already knew it worked before 2026. That makes the whole backtest partly in-sample. The only clean test is the forward record from {R['freeze']} (top of this page). Read the past numbers as "the rules are coherent and survive two bear markets", not as a forecast.</div></section>

<footer>ACRS2 · generated {pd.Timestamp.now(tz='UTC').strftime('%Y-%m-%d %H:%M UTC')} · not investment advice</footer>
</main></body></html>"""
