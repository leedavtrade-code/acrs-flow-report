"""ACRS2_Insiders.html: the forward insider-purchase ledger and its running scoreboard."""
import html

import numpy as np
import pandas as pd

from ..report import CSS as BASE

CSS = BASE + """
main{max-width:1180px}
.empty{padding:22px;border:1px dashed var(--line);border-radius:10px;color:var(--mute);text-align:center}
"""


def _p(v, s=True):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "–"
    return (f"{v*100:+.1f}%" if s else f"{v*100:.0f}%").replace("-", "−")


def render(led, summ, last_day, start):
    e = html.escape
    rows = ""
    if len(led):
        led = led.copy()
        led["value"] = pd.to_numeric(led["value"], errors="coerce")
        led = led.sort_values(["filed", "value"], ascending=[False, False])
        for r in led.itertuples():
            c1, c3 = getattr(r, "ex_1m", np.nan), getattr(r, "ex_3m", np.nan)
            cls = lambda v: "p" if isinstance(v, float) and v > 0 else ("n" if isinstance(v, float) and v < 0 else "")
            rows += (f"<tr><td class='l'>{e(r.filed)}</td><td class='l'><b>{e(r.ticker)}</b> <span class='sub'>{e(str(r.company))}</span></td>"
                     f"<td class='l'>{e(str(r.owner))}</td><td class='l sub'>{e(str(r.role))}</td><td>{e(str(r.trans_date))}</td>"
                     f"<td>${float(r.price):,.2f}</td><td>${r.value:,.0f}</td>"
                     f"<td class='{cls(c1)}'>{_p(c1) if isinstance(c1, float) and np.isfinite(c1) else 'pending'}</td>"
                     f"<td class='{cls(c3)}'>{_p(c3) if isinstance(c3, float) and np.isfinite(c3) else 'pending'}</td></tr>")
    table = (f"<div class='tw'><table><thead><tr><th class='l'>Filed</th><th class='l'>Company</th><th class='l'>Insider</th>"
             f"<th class='l'>Role</th><th>Traded</th><th>Price</th><th>Value</th><th>1 month vs RSP</th><th>3 months vs RSP</th>"
             f"</tr></thead><tbody>{rows}</tbody></table></div>") if rows else \
        f"<div class='empty'>No purchases recorded yet. The record starts with filings on {start.isoformat()}, and the first scores appear about a month after the first purchase.</div>"
    s1, s3 = summ.get("ex_1m", {}), summ.get("ex_3m", {})
    tile = lambda lab, s: (f"<div class='kpi'><span>{lab}</span><b>{_p(s.get('mean'))}</b>"
                           f"<small>{s.get('n', 0)} scored · median {_p(s.get('median'))} · beat RSP {_p(s.get('hit'), False)}"
                           f" · t {s['t']:.1f}</small></div>" if s.get("n") and s.get("t") is not None else
                           f"<div class='kpi'><span>{lab}</span><b>–</b><small>{s.get('n', 0)} scored so far</small></div>")
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ACRS2 Insider Ledger</title><style>{CSS}</style></head><body><main>
<h1>ACRS2 · Insider Ledger</h1>
<div class="sub">Officer and director open-market purchases in S&P 500 companies, from SEC Form 4 filings · filings processed through {e(last_day)} · not investment advice · <a href="ACRS2_Stocks.html">stock lab →</a></div>

<div class="verdict"><p><b>Why this exists.</b> On 2013–2026 history, insider purchases showed a weak short-term hint: the month after
the filing beat the average stock by about 2% a year, positive in 11 of 14 years. It wasn't strong enough to trust (t-stat 1.9; the bar was 2.5), and longer horizons showed nothing.
This ledger records every new purchase from {start.isoformat()} onward and scores it once its result is known. Because no one can fit rules to filings that haven't happened yet,
this is the only fully clean test.</p>
<p><b>How to read it.</b> Each purchase is measured from the close of the first trading day after it became public, against RSP (the equal-weight S&P 500).
The scoreboard counts each company and filing day once. Treat it as unproven until there are at least 100 scored events and the t-stat stays above 2.</p></div>

<div class="kpis">{tile("Average 1-month result vs RSP", s1)}{tile("Average 3-month result vs RSP", s3)}</div>

<section><h2>Ledger</h2>
<p class="lead">Newest first. Rows are added daily and never edited. "Pending" means the holding period hasn't finished yet.</p>
{table}</section>

<section><h2>Method</h2><ol class="rules">
<li><b>Source.</b> SEC's daily filing index, read the morning after each filing day. Each S&P 500 Form 4 is opened and parsed. Checked against SEC's bulk data for two past days: identical companies, insiders and amounts.</li>
<li><b>What counts.</b> Transaction code P (open-market purchase) by someone listed as a director or officer. Sales, grants, option exercises and 10%-holder-only filings are ignored.</li>
<li><b>Timing.</b> Insiders must file within 2 business days of trading. Historically the price moved about 0% between the trade and the filing, so the filing delay costs very little.</li>
<li><b>Scoring.</b> Stock total return minus RSP total return, starting at the close of the first trading day after the filing date, over 21 and 63 trading days.</li>
</ol></section>
<footer>ACRS2 Insider Ledger · updated daily by <code>python -m acrs2.stocks.insider_ledger</code></footer>
</main></body></html>"""
