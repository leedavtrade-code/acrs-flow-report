#!/usr/bin/env python3
"""ACRS hidden gems: under-followed US small and mid caps whose own insiders are buying.

    python picks/gems.py     # weekly, about a minute -> ACRS_Hidden_Gems.html, picks/gems*.json

Own model. The insider part follows logic Barebone AI describes publicly (open-market buys only; stronger
when several insiders buy together, in size, after a drop). The coverage, business and trend parts are ours.
A stock must pass every gate, then earns one point per check. Top TOP_N by score are the gems.
GATES, CHECKS and TOP_N are frozen as hg-v1.0; a change is a new version with a new record.
Separate from the ACRS shortlist: nothing here feeds the live model.
"""
import html
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import numpy as np

import pick_cards as P

ROOT, HERE = P.ROOT, P.HERE
RECORD = HERE / 'gems_record.json'
VERSION, START, JUDGE_ON, TOP_N = 'hg-v1.0', '2026-12-22', '2027-12-23', 10
BENCH = 'IWM'                    # Russell 2000 ETF: the fair yardstick for this size of company
HORIZONS = (21, 63, 126)         # sessions; 63 is the registered one
REPEAT_AFTER = 126               # sessions before the same stock may be recorded again
GATES = {'cap_min': 3e8, 'cap_max': 1e10, 'price_min': 3, 'dollar_volume': 2e6, 'analysts_max': 6,
         'days': 90, 'one_buyer': 250e3, 'each_of_two': 25e3, 'history': 200, 'vol_min': 0.10}
EXCHANGES = {'NYQ', 'NMS', 'NGM', 'NCM', 'ASE'}


ENTITY = re.compile(r'\b(l\.?\s?l\.?\s?c|l\.?\s?p|inc|ltd|corp|trust|fund|partners|holdings|capital|company|gp|group|management|foundation)\b', re.I)


def raw(d, k):
    v = (d or {}).get(k)
    return v.get('raw') if isinstance(v, dict) else v


# ---------------------------------------------------------------- data

def universe(s, crumb, sp500):
    """US-listed stocks by size and liquidity, S&P 500 removed. Returns (quotes, session, crumb)."""
    ops = [{'operator': 'eq', 'operands': ['region', 'us']},
           {'operator': 'btwn', 'operands': ['intradaymarketcap', GATES['cap_min'], GATES['cap_max']]},
           {'operator': 'gt', 'operands': ['avgdailyvol3m', 50000]}, {'operator': 'gt', 'operands': ['intradayprice', GATES['price_min']]}]
    out, off, total = {}, 0, None
    while total is None or off < total:
        body = {'size': 250, 'offset': off, 'sortField': 'intradaymarketcap', 'sortType': 'DESC', 'quoteType': 'EQUITY',
                'query': {'operator': 'AND', 'operands': ops}, 'userId': '', 'userIdType': 'guid'}
        for attempt in range(4):
            r = s.post('https://query1.finance.yahoo.com/v1/finance/screener', params={'crumb': crumb}, json=body, timeout=30)
            if r.ok:
                break
            time.sleep(2)
            s = P.session()                     # a crumb is sometimes refused: sign in again
            crumb = P.yahoo_auth(s)
        r.raise_for_status()
        d = r.json()['finance']['result'][0]
        total, off = d['total'], off + 250
        out.update({q['symbol']: q for q in d['quotes']})
        if not d['quotes']:
            break
    keep = [q for t, q in out.items() if t not in sp500 and q.get('exchange') in EXCHANGES
            and GATES['cap_min'] <= (q.get('marketCap') or 0) <= GATES['cap_max']
            and (q.get('averageDailyVolume3Month') or 0) * q['regularMarketPrice'] >= GATES['dollar_volume']]
    return keep, s, crumb


def summaries(s, crumb, tickers):
    def one(t):
        d = P.get_json(s, f'https://query1.finance.yahoo.com/v10/finance/quoteSummary/{t}',
                       {'modules': 'insiderTransactions,financialData,defaultKeyStatistics,assetProfile', 'crumb': crumb})
        res = d and d['quoteSummary']['result']
        return t, res[0] if res else None
    with ThreadPoolExecutor(8) as p:
        return {t: v for t, v in p.map(one, tickers) if v}


# ---------------------------------------------------------------- model

def insider_case(trades, asof, bars=None):
    """90-day open-market buying by officers and directors as people; companies and trusts are left out. With bars, a buy priced more than 15% away from that
    day's close is dropped: it was a private deal, an IPO allotment or bad data, not a market purchase."""
    t = [x for x in trades if P.days_before(asof, GATES['days']) <= x['on'] <= asof and not x['owner10'] and not ENTITY.search(x['who'])]
    if bars is not None:
        def real(x):
            d = max((d for d in bars if d <= x['on']), default=None)
            return d is not None and abs(x['price'] / bars[d][3] - 1) <= 0.15
        t = [x for x in t if x['kind'] == 'sell' or real(x)]
    buys, sold = [x for x in t if x['kind'] == 'buy'], sum(x['value'] for x in t if x['kind'] == 'sell')
    by = {}
    for x in buys:
        by[x['who']] = by.get(x['who'], 0) + x['value']
    real_buyers = {w: v for w, v in by.items() if v >= GATES['each_of_two']}
    bought = sum(by.values())
    ok = bought > sold and (len(real_buyers) >= 2 or max(by.values(), default=0) >= GATES['one_buyer'])
    together = 0
    for x in buys:
        window = {y['who'] for y in buys if x['on'] <= y['on'] <= P.days_before(x['on'], -30) and y['who'] in real_buyers}
        together = max(together, len(window))
    boss = sorted({x['who'] for x in buys if x['who'] in real_buyers and ('Chief Executive' in x['role'] or 'Chief Financial' in x['role'])})
    return {'ok': ok, 'bought': bought, 'sold': sold, 'buyers': sorted(real_buyers, key=lambda w: -real_buyers[w]), 'together': together,
            'boss': boss, 'last': max((x['on'] for x in buys), default=None),
            'avg_price': bought / sum(x['shares'] for x in buys) if buys else None,
            'roles': {x['who']: x['role'] for x in buys}}


def business(v, cap):
    f, k = v.get('financialData') or {}, v.get('defaultKeyStatistics') or {}
    usd = raw(f, 'financialCurrency') == 'USD'     # a yuan cash flow over a dollar market cap means nothing
    fcf = raw(f, 'freeCashflow')
    y = fcf / cap if fcf is not None and usd else None     # above 40% is nearly always a feed error, so it is dropped below
    a = v.get('assetProfile') or {}
    return {'fund': (a.get('industry') or '').startswith(('Asset Management', 'Closed-End')) and not a.get('fullTimeEmployees'),
            'analysts': raw(f, 'numberOfAnalystOpinions') or 0, 'income': raw(k, 'netIncomeToCommon'), 'revenue': raw(f, 'totalRevenue'),
            'ocf': raw(f, 'operatingCashflow'), 'growth': raw(f, 'revenueGrowth'), 'debt_equity': raw(f, 'debtToEquity'),
            'fcf_yield': y if y is not None and y <= 0.40 else None, 'short_float': raw(k, 'shortPercentOfFloat')}


def passes_business(b):
    return not b['fund'] and b['analysts'] <= GATES['analysts_max'] and (b['revenue'] or 0) > 0 and (b['income'] or 0) > 0 and (b['ocf'] or 0) > 0


def checks(ins, b, price, ma50, high90):
    """One point each. A missing number earns no point and is shown as 'no data'."""
    drop = ins['avg_price'] / high90 - 1
    has = lambda v, test: None if v is None else bool(test(v))
    return [
        ('Several insiders within 30 days', ins['together'] >= 2, f"{ins['together']} buying together" if ins['together'] >= 2 else '1 buyer'),
        ('Seven-figure buying', ins['bought'] >= 1e6, P.money(ins['bought'])),
        ('Bought after a 20%+ drop', drop <= -0.20, f'paid {abs(drop) * 100:.0f}% {"below" if drop < 0 else "above"} the 90-day high'),
        ('CEO or CFO is buying', bool(ins['boss']), ', '.join(ins['boss']) or 'no'),
        ('Barely covered (3 analysts or fewer)', b['analysts'] <= 3, f"{b['analysts']} analyst{'s' * (b['analysts'] != 1)}"),
        ('Sales growing 10%+', has(b['growth'], lambda g: g >= 0.10), 'no data' if b['growth'] is None else f"{b['growth'] * 100:+.0f}%"),
        ('Free cash flow yield 5%+', has(b['fcf_yield'], lambda y: y >= 0.05), 'no data' if b['fcf_yield'] is None else f"{b['fcf_yield'] * 100:.1f}%"),
        ('Low debt (under half of equity)', has(b['debt_equity'], lambda d: d < 50), 'no data' if b['debt_equity'] is None else f"{b['debt_equity']:.0f}% of equity"),
        ('Above its 50-day average', price >= ma50, f'{(price / ma50 - 1) * 100:+.1f}%'),
    ]


def evaluate(q, v, bars, asof):
    """A scored row, or None if any gate fails."""
    b = business(v, q['marketCap'])
    ins = insider_case(P.parse_insiders(v)['trades'], asof, bars)
    past = [d for d in sorted(bars) if d <= asof]
    vol = P.vol63(bars, asof)
    if not passes_business(b) or not ins['ok'] or len(past) < GATES['history'] or vol is None or vol < GATES['vol_min']:
        return None
    window = [bars[d][3] for d in past if P.days_before(ins['last'], 90) <= d <= ins['last']]
    c = checks(ins, b, bars[past[-1]][2], P.ma50(bars, asof), max(window))
    a = v.get('assetProfile') or {}
    return {'ticker': q['symbol'], 'name': q.get('longName') or q.get('shortName') or q['symbol'], 'sector': a.get('sector') or '',
            'industry': a.get('industry') or '', 'about': (a.get('longBusinessSummary') or '')[:600], 'cap': q['marketCap'],
            'price': round(bars[past[-1]][3], 2), 'vol': vol, 'score': sum(x[1] is True for x in c), 'checks': c,
            'insiders': ins, 'short_float': b['short_float']}


def rank(rows):
    return sorted(rows, key=lambda r: (-r['score'], -r['insiders']['bought'] / r['cap']))


# ---------------------------------------------------------------- forward record

def add_to_record(record, rows, asof, calendar):
    """Append every stock that passes the gates, gem or not, so the score itself can be judged."""
    for i, r in enumerate(rows):
        prior = [x['on'] for x in record if x['ticker'] == r['ticker']]
        if prior and sum(d > max(prior) for d in calendar if d <= asof) < REPEAT_AFTER:
            continue
        record.append({'ticker': r['ticker'], 'on': asof, 'gem': i < TOP_N, 'score': r['score'], 'price': r['price'], 'model': VERSION})
    return record


def outcomes(record, bars, calendar):
    """Return minus IWM's, from the first close after the listing date. None until enough days have passed."""
    out = []
    for r in record:
        b, i0 = bars.get(r['ticker']) or {}, next((i for i, d in enumerate(calendar) if d > r['on']), None)
        row = dict(r)
        for h in HORIZONS:
            row[h] = None
            if i0 is not None and i0 + h < len(calendar):
                a, z = calendar[i0], calendar[i0 + h]
                last = max((d for d in b if d <= z), default=None)     # a delisted stock is held at its last price, not dropped
                if a in b and last and last >= a:
                    row[h] = b[last][2] / b[a][2] - bars[BENCH][z][2] / bars[BENCH][a][2]
        out.append(row)
    return out


def scoreboard(rows):
    out = {}
    for name, group in (('gems', [r for r in rows if r['gem']]), ('others', [r for r in rows if not r['gem']])):
        out[name] = {'listed': len(group)}
        for h in HORIZONS:
            x = np.array([r[h] for r in group if r[h] is not None])
            out[name][h] = {'n': len(x)} if len(x) < 3 else {
                'n': len(x), 'mean': float(x.mean()), 'median': float(np.median(x)), 'beat': float((x > 0).mean()),
                't': float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if x.std() > 0 else None}
    return out


# ---------------------------------------------------------------- page

CSS = P.CSS + """
.sc{font-weight:700;color:var(--blue)} .ck li:before{width:18px} .ck .y:before{content:'✓';color:var(--green)} .ck .n:before{content:'✗';color:var(--dim)} .ck .n{color:var(--dim)}
.co{font-weight:600} details{margin-top:8px;font-size:13px} summary{cursor:pointer;color:var(--blue)}
"""


def render(rep):
    e = html.escape

    def card(i, r):
        ins = r['insiders']
        who = ''.join(f"<li>{e(w)}, {e(ins['roles'][w])}</li>" for w in ins['buyers'][:4])
        ck = ''.join(f'<li class="{"y" if ok else "n"}">{e(n)}: {e(d)}</li>' for n, ok, d in r['checks'])
        short = f" · {r['short_float'] * 100:.0f}% of shares sold short" if (r['short_float'] or 0) >= 0.10 else ''
        return f"""<article class="card"><div class="top"><span class="tk">{i}. {e(r['ticker'])}</span><span class="sc">{r['score']} of 9</span></div>
<div class="co">{e(r['name'])}</div><div class="dim">{e(r['industry'])} · {P.money(r['cap'])} company · ${r['price']:,.2f} · volatility {r['vol'] * 100:.0f}%{short}</div>
<p class="why">Insiders bought {P.money(ins['bought'])} in 90 days, latest {ins['last']}{f", and sold {P.money(ins['sold'])}" if ins['sold'] else ', and sold none'}.</p>
<ul class="g">{who}</ul><ul class="ck" style="margin-top:8px">{ck}</ul><details><summary>What the company does</summary>{e(r['about'].rsplit('. ', 1)[0])}.</details></article>"""

    rest = ''.join(f"<tr><td><b>{e(r['ticker'])}</b></td><td>{e(r['name'])}<br><span class='dim'>{e(r['industry'])}</span></td><td>{r['score']}</td><td>{P.money(r['insiders']['bought'])}</td></tr>" for r in rep['rows'][TOP_N:])
    sb = rep['scoreboard']

    def cell(x):
        return f"{x['n']} done" if 'mean' not in x else f"{x['mean'] * 100:+.1f}%<br><span class='dim'>{x['n']} done, {x['beat'] * 100:.0f}% beat</span>"
    score = ''.join(f"<tr><td>{lab}</td><td>{sb[k]['listed']}</td>" + ''.join(f'<td>{cell(sb[k][h])}</td>' for h in HORIZONS) + '</tr>'
                    for k, lab in (('gems', 'Gems (top 10)'), ('others', 'Passed, not top 10')))
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ACRS Hidden Gems</title><style>{CSS}</style></head><body>
<p><a href="ACRS_Flow_Report.html">← Flow report</a> · <a href="ACRS_Pick_Cards.html">Pick cards</a></p>
<h1>ACRS Hidden Gems</h1><p class="dim">Prices to {rep['asof']} · {rep['scanned']:,} US stocks outside the S&amp;P 500 scanned, {len(rep['rows'])} passed every gate</p>
<div class="panel" style="margin:12px 0"><p><b>The insider rule failed its backtest.</b> From 2013 to 2026, small and mid caps that passed it did no better than similar stocks (-0.15% a quarter, t-stat -0.4). Use this as a reading list, not to pick buys. The full 0 to 9 score could not be backtested. Combining it with momentum, value, quality, buybacks, earnings or fund buying did not help. The one real effect is short: after a CEO or CFO buys at a smaller company, the price drifts up for about 10 trading days, roughly the size of trading costs. Purchases older than that carry no tested edge.</p></div>
<div class="grid">{''.join(card(i + 1, r) for i, r in enumerate(rep['rows'][:TOP_N]))}</div>
<h2>Also passed</h2><div class="panel"><table class="t"><tr><th>Stock</th><th>Company</th><th>Score</th><th>Insiders bought</th></tr>{rest or '<tr><td>None</td></tr>'}</table></div>
<h2>How the model works</h2><div class="panel"><p><b>Gates, all required:</b> $300M to $10B in size, $2M+ traded a day, {GATES['analysts_max']} analysts or fewer, a real company rather than a fund, profitable with positive operating cash flow, 200+ days of trading history, and officers or directors buying more than they sold in 90 days (two people with $25K+ each, or one with $250K+). Only open-market purchases by people, near the market price, count.</p>
<p><b>Score:</b> one point for each of the nine checks on the card. Ties go to the larger purchase relative to company size.</p>
<p class="dim">Banks rarely report debt or free cash flow in this feed, so they can miss up to two points. Yahoo's insider feed misses some filings.</p></div>
<h2>Is it working?</h2><div class="panel"><p class="dim">Average return minus {BENCH} (small-company ETF), counted from the first close after a stock is listed here. Recording began {START}.</p>
<table><tr><th></th><th>Listed</th><th>1 month</th><th>3 months</th><th>6 months</th></tr>{score}</table>
<p class="dim">Judged once, on or after {JUDGE_ON}: useful only if 40+ gems have a 3-month result, the average beats {BENCH} with a t-stat of 2.5 or more, the median is positive, and gems beat the ones that only passed.</p></div>
<p class="dim" style="margin-top:14px">Research tooling, not investment advice.</p></body></html>
"""


def main():
    s = P.session()
    members = set(P.sp500(s))
    crumb = P.yahoo_auth(s)
    if not crumb:
        raise SystemExit('Yahoo sign-in refused; nothing written. Try again later.')
    quotes, s, crumb = universe(s, crumb, members)
    info = summaries(s, crumb, [q['symbol'] for q in quotes])
    if len(info) < 0.9 * len(quotes):
        raise SystemExit(f'only {len(info)} of {len(quotes)} stocks loaded; nothing written')
    today = datetime.now(P.NY).date().isoformat()
    short = [q for q in quotes if q['symbol'] in info and passes_business(business(info[q['symbol']], q['marketCap']))
             and insider_case(P.parse_insiders(info[q['symbol']])['trades'], today)['ok']]
    record = json.loads(RECORD.read_text()) if RECORD.exists() else []
    bars = P.fetch_all(s, sorted({BENCH, *(q['symbol'] for q in short), *(r['ticker'] for r in record)}))
    calendar = sorted(d for d, b in bars[BENCH].items() if b[0] is not None)
    asof = max(bars[BENCH])
    rows = rank([r for r in (evaluate(q, info[q['symbol']], bars[q['symbol']], asof) for q in short if bars[q['symbol']]) if r])
    record = add_to_record(record, rows, asof, sorted(bars[BENCH]))
    rep = {'version': VERSION, 'asof': asof, 'scanned': len(quotes), 'rows': rows, 'scoreboard': scoreboard(outcomes(record, bars, calendar))}
    RECORD.write_text(json.dumps(record, indent=1) + '\n')
    (HERE / 'gems.json').write_text(json.dumps(rep, indent=1) + '\n')
    (ROOT / 'ACRS_Hidden_Gems.html').write_text(render(rep), encoding='utf-8')
    print(f'prices to {asof}: scanned {len(quotes)}, shortlisted {len(short)}, passed {len(rows)}, recorded {len(record)}')
    for r in rows[:TOP_N]:
        print(f"  {r['ticker']:6} {r['score']}/9  {r['name'][:38]:38} {P.money(r['cap']):>7} insiders {P.money(r['insiders']['bought'])}")


if __name__ == '__main__':
    main()
