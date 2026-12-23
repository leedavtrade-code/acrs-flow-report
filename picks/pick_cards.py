#!/usr/bin/env python3
"""ACRS pick cards + paper book.

    python picks/pick_cards.py     # after each daily refresh -> ACRS_Pick_Cards.html, picks/*.json

Reads the board the builder embeds in index.html, labels each live name Clear / Caution / Avoid,
and forward-tests the label: two $10,000 paper books buy the same published triggers with the same
engine, one takes all that ACRS allows, the other only the Clear ones. Changes nothing in the live model.

Registered before the first signal as `pick-card-clear-filter` in ml/experiments.json.
RULES is frozen: changing any value is a new experiment with a new START.
Needs numpy and requests.
"""
import csv
import html
import io
import json
import re
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import requests

ROOT = Path(__file__).resolve().parent.parent
HERE = Path(__file__).resolve().parent
LEDGER = HERE / 'signal_ledger.json'
NY = ZoneInfo('America/New_York')

START = '2026-12-23'      # first trigger date that counts; nothing earlier is scored
JUDGE_ON = '2027-12-23'
RULES = {
    'version': 'pc-v1.0',
    'earnings_days': 14,      # Avoid: ACRS's own entry block (spec section 9), so neither book buys these
    'crash_quintile': 5,      # Caution: 63-day volatility in this fifth of the S&P 500
    'corr_max': 0.80, 'corr_days': 60,   # Caution: moves with a paper holding (the board's own DUP threshold)
}
BOOK = {'capital': 10000.0, 'risk': 0.01, 'cap': 0.25, 'slots': 6, 'per_sector': 2,
        'stop_atr': 2.5, 'cost': 0.001}
# Display thresholds for insider activity. Not part of the label: insider buying failed its own test (ACRS2 trial 11).
INSIDER = {'days': 90, 'min_value': 10e3, 'big_value': 1e6, 'dip': 0.20, 'holder_move': 0.10}
# ACRS2 trial 10 (S&P 500, 2013-2025): share of stocks that fell 30%+ from a peak within 12 months
CRASH_ODDS = {1: 13, 2: 18, 3: 22, 4: 30, 5: 44}
ACRS2_BRANCH = 'origin/claude/acrs-recreation-improved-r03t20'
SP500_URL = 'https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv'


# ---------------------------------------------------------------- inputs

def embedded(text):
    m = re.search(r'const D\s*=\s*', text)
    if not m:
        raise ValueError('no embedded data object')
    return json.JSONDecoder().raw_decode(text[m.end():])[0]


def published_boards():
    """Every index.html committed since START, oldest first, then the working copy.
    Walking history means a day this script was not run is still picked up."""
    git = lambda *a: subprocess.run(['git', '-C', str(ROOT), *a], capture_output=True, text=True, check=True).stdout
    boards = []
    for h in git('log', '--reverse', f'--since={START}T00:00:00', '--format=%H', '--', 'index.html').split():
        boards.append(embedded(git('show', f'{h}:index.html')))
    boards.append(embedded((ROOT / 'index.html').read_text(encoding='utf-8')))
    return boards


def session():
    s = requests.Session()
    s.headers['User-Agent'] = 'Mozilla/5.0'
    return s


def parse_chart(res, now=None):
    """Chart JSON -> {date: (open, low, close, raw_close)}, dividend- and split-adjusted like the
    board's MA50. Yahoo can leave the newest bar blank for hours; its close is then taken from the
    quote, with open/low None, so cards can use it but the paper book waits for the full bar.
    A bar for a US session that has not closed yet is dropped."""
    now = now or datetime.now(NY)
    q, adj = res['indicators']['quote'][0], res['indicators']['adjclose'][0]['adjclose']
    meta, bars = res['meta'], {}
    mday = datetime.fromtimestamp(meta['regularMarketTime'], NY).date().isoformat()
    for i, ts in enumerate(res['timestamp']):
        d = datetime.fromtimestamp(ts, NY).date().isoformat()
        if d == now.date().isoformat() and (now.hour, now.minute) < (16, 15):
            continue
        o, l, c, a = q['open'][i], q['low'][i], q['close'][i], adj[i]
        if None not in (o, l, c, a):
            bars[d] = (o * a / c, l * a / c, a, c)
        elif d == mday:
            p = meta['regularMarketPrice']
            bars[d] = (None, None, p, p)
    return bars


def fetch_bars(s, ticker, rng='2y'):
    for attempt in range(3):
        try:
            r = s.get(f'https://query1.finance.yahoo.com/v8/finance/chart/{ticker}',
                      params={'range': rng, 'interval': '1d'}, timeout=30)
            r.raise_for_status()
            return parse_chart(r.json()['chart']['result'][0])
        except Exception:
            time.sleep(1 + attempt)
    return {}


def fetch_all(s, tickers):
    with ThreadPoolExecutor(12) as p:
        return dict(zip(tickers, p.map(lambda t: fetch_bars(s, t), tickers)))


def yahoo_auth(s):
    """Yahoo's quote endpoints need a cookie and a matching crumb. None if it refuses."""
    for attempt in range(3):
        try:
            s.get('https://fc.yahoo.com', timeout=20)
            r = s.get('https://query1.finance.yahoo.com/v1/test/getcrumb', timeout=20)
            if r.ok and r.text and len(r.text) < 40:
                return r.text
        except requests.RequestException:
            pass
        time.sleep(2 + 3 * attempt)
    return None


def get_json(s, url, params):
    for attempt in range(3):
        try:
            r = s.get(url, params=params, timeout=30)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            return r.json()
        except (requests.RequestException, ValueError):
            time.sleep(1 + 2 * attempt)
    return None


def fetch_earnings(s, crumb, tickers):
    """{ticker: (date, is_estimate)}. A stock Yahoo has no date for is left out and shown as not checked."""
    out = {}
    for i in range(0, len(tickers), 50):
        d = get_json(s, 'https://query1.finance.yahoo.com/v7/finance/quote',
                     {'symbols': ','.join(tickers[i:i + 50]), 'crumb': crumb})
        for x in d['quoteResponse']['result'] if d else []:
            if x.get('earningsTimestampStart'):
                out[x['symbol']] = (datetime.fromtimestamp(x['earningsTimestampStart'], NY).date().isoformat(),
                                    bool(x.get('isEarningsDateEstimate')))
    return out


def parse_insiders(result):
    """Yahoo's Form 4 feed -> open-market buys and sells only. Grants, option exercises and gifts are
    pay or housekeeping, not a view on the stock, so they are dropped."""
    trades = []
    for x in (result.get('insiderTransactions') or {}).get('transactions') or []:
        text, value, shares = x.get('transactionText') or '', (x.get('value') or {}).get('raw'), (x.get('shares') or {}).get('raw')
        kind = 'buy' if text.startswith('Purchase at') else 'sell' if text.startswith('Sale at') else None
        if kind and value and shares:
            role = x.get('filerRelation') or ''
            trades.append({'on': x['startDate']['fmt'], 'who': (x.get('filerName') or '').title(), 'role': role, 'kind': kind,
                           'value': value, 'shares': shares, 'price': value / shares, 'owner10': 'beneficial owner' in role.lower()})
    # related filers (a trust and its owner, say) report the same trade separately: keep one, the director or officer first
    trades = list({(x['on'], x['kind'], x['shares'], x['value']): x for x in sorted(trades, key=lambda x: not x['owner10'])}.values())
    holders = [{'name': h['organization'], 'held': (h.get('pctHeld') or {}).get('raw'), 'change': (h.get('pctChange') or {}).get('raw'),
                'asof': h['reportDate']['fmt']} for h in (result.get('institutionOwnership') or {}).get('ownershipList') or []]
    return {'trades': trades, 'holders': holders}


def fetch_insiders(s, crumb, tickers):
    def one(t):
        d = get_json(s, f'https://query1.finance.yahoo.com/v10/finance/quoteSummary/{t}',
                     {'modules': 'insiderTransactions,institutionOwnership', 'crumb': crumb})
        res = d and d['quoteSummary']['result']
        return t, parse_insiders(res[0]) if res else None
    with ThreadPoolExecutor(8) as p:
        return {t: v for t, v in p.map(one, tickers) if v}


def sec_ledger():
    """ACRS2's own Form 4 ledger, read from the SEC: this checkout if present, else its branch. '' if neither."""
    f = ROOT / 'acrs2' / 'insider_ledger.csv'
    if f.exists():
        return f.read_text()
    r = subprocess.run(['git', '-C', str(ROOT), 'show', f'{ACRS2_BRANCH}:acrs2/insider_ledger.csv'], capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else ''


def person(name):
    return ' '.join(re.sub(r'[^a-z ]', '', name.lower()).split()[:2])


def add_sec(insiders, text):
    """Yahoo drops some filings. Where the SEC ledger shows more bought by a person over the days it
    lists for them, its rows replace Yahoo's for those days. Returns the last filing day covered."""
    groups, last = {}, None
    for x in csv.DictReader(io.StringIO(text)):
        groups.setdefault((x['ticker'].replace('.', '-'), person(x['owner'])), []).append(x)
        last = max(last or '', x['filed'])
    for (t, who), rows in groups.items():
        info = insiders.setdefault(t, {'trades': [], 'holders': []})
        lo, hi = min(x['trans_date'] for x in rows), max(x['trans_date'] for x in rows)
        same = [y for y in info['trades'] if y['kind'] == 'buy' and person(y['who']) == who and lo <= y['on'] <= hi]
        if sum(float(x['value']) for x in rows) <= sum(y['value'] for y in same) * 1.01:
            continue
        name = same[0]['who'] if same else rows[0]['owner'].title()
        info['trades'] = [y for y in info['trades'] if y not in same] + [
            {'on': x['trans_date'], 'who': name, 'role': x['role'].split(';')[-1].strip() or x['role'], 'kind': 'buy', 'value': float(x['value']),
             'shares': float(x['shares']), 'price': float(x['price']), 'owner10': False} for x in rows if float(x['shares']) > 0]
    return last


def sp500(s):
    """Current members; the last good copy is kept in the repo as a fallback."""
    f = HERE / 'sp500.txt'
    try:
        r = s.get(SP500_URL, timeout=30)
        r.raise_for_status()
        names = [row['Symbol'].replace('.', '-') for row in csv.DictReader(io.StringIO(r.text))]
        if len(names) > 450:
            f.write_text('\n'.join(names) + '\n')
    except Exception as e:
        print('warning: using saved S&P 500 list:', type(e).__name__)
    return f.read_text().split()


# ---------------------------------------------------------------- measures (all as of a date)

def closes(bars, asof):
    return np.array([bars[d][2] for d in sorted(bars) if d <= asof])


def ma50(bars, asof):
    c = closes(bars, asof)
    return float(c[-50:].mean()) if len(c) >= 50 else None


def vol63(bars, asof):
    c = closes(bars, asof)
    return float(np.diff(np.log(c[-64:])).std(ddof=1) * np.sqrt(252)) if len(c) >= 64 else None


def correlation(a, b, asof, n):
    days = sorted(d for d in a if d in b and d <= asof)[-(n + 1):]
    if len(days) < n + 1:
        return None
    x, y = (np.diff(np.log([z[d][2] for d in days])) for z in (a, b))
    return float(np.corrcoef(x, y)[0, 1])


def crash_quintile(vol, cross):
    if vol is None or len(cross) < 100:
        return None
    return min(5, int(np.mean(np.asarray(cross) < vol) * 5) + 1)


def days_until(day, asof):
    """Calendar days from asof to day; None if there is no usable date or it has passed."""
    if not re.fullmatch(r'\d{4}-\d\d-\d\d', str(day or '')) or day < asof:
        return None
    return (datetime.fromisoformat(day) - datetime.fromisoformat(asof)).days


def board_earnings(x, generated):
    """The board shows a date, or 'earnings in Nd - blocks entry' counted from the day it was built."""
    e = x.get('earnings') or ''
    m = re.search(r'earnings in (\d+)d', e)
    return days_before(generated[:10], -int(m[1])) if m else e or None


def verdict(ticker, asof, bars, cross, earnings, held):
    """The frozen label. Uses prices up to `asof` only. held = {ticker: bars} of paper holdings."""
    b = bars.get(ticker) or {}
    out = {'avoid': [], 'caution': [], 'unchecked': []}
    m, c = ma50(b, asof), closes(b, asof)
    if m is None:
        out['caution'].append('not enough price history to check')
        return 'Caution', out, {}
    v = vol63(b, asof)
    q = crash_quintile(v, cross)
    if c[-1] < m:
        out['avoid'].append(f'closed below its 50-day average ({c[-1]:.2f} vs {m:.2f}), which is your sell rule')
    n = days_until(earnings, asof)
    if n is None:
        out['unchecked'].append('earnings date')
    elif n <= RULES['earnings_days']:
        out['avoid'].append(f'earnings in {n} day{"s" * (n != 1)} ({earnings}); ACRS blocks entry inside {RULES["earnings_days"]} days')
    if q is None:
        out['caution'].append('crash risk could not be rated')
    elif q >= RULES['crash_quintile']:
        out['caution'].append(f'in the most volatile fifth of the S&P 500: {CRASH_ODDS[q]}% of these fell 30%+ within a year')
    for h, hb in held.items():
        r = correlation(b, hb, asof, RULES['corr_days']) if h != ticker else None
        if r is not None and r >= RULES['corr_max']:
            out['caution'].append(f'moves with {h}, already in the paper book (correlation {r:.2f})')
    label = 'Avoid' if out['avoid'] else 'Caution' if out['caution'] else 'Clear'
    return label, out, {'ma50': m, 'vol': v, 'quintile': q, 'close': float(c[-1])}


# ---------------------------------------------------------------- insiders (context only, never in the label)

def money(v):
    return f'${v / 1e9:.1f}B' if v >= 1e9 else f'${v / 1e6:.1f}M' if v >= 1e6 else f'${v / 1e3:.0f}K'


def days_before(day, n):
    return (datetime.fromisoformat(day) - timedelta(days=n)).date().isoformat()


def insider_summary(info, asof):
    """Last 90 days for one stock."""
    if info is None:
        return None
    t = [x for x in info['trades'] if days_before(asof, INSIDER['days']) <= x['on'] <= asof]
    buys, sells = [x for x in t if x['kind'] == 'buy'], [x for x in t if x['kind'] == 'sell']
    moved = [h for h in info['holders'] if h['change'] is not None and abs(h['change']) >= INSIDER['holder_move']]
    return {'buyers': sorted({x['who'] for x in buys}), 'buy_value': sum(x['value'] for x in buys),
            'sellers': len({x['who'] for x in sells}), 'sell_value': sum(x['value'] for x in sells),
            'holders': sorted(moved, key=lambda h: -(h['held'] or 0))[:3]}


def insider_screens(insiders, bars, asof):
    """Across the S&P 500 and the board: biggest buyers, clusters, and buys after a drop."""
    people, clusters = {}, []
    for t, info in insiders.items():
        buys = [x for x in info['trades'] if x['kind'] == 'buy' and days_before(asof, INSIDER['days']) <= x['on'] <= asof]
        for x in buys:
            p = people.setdefault((t, x['who']), {'ticker': t, 'who': x['who'], 'role': x['role'], 'value': 0, 'shares': 0,
                                                  'last': x['on'], 'owner10': x['owner10']})
            p['value'] += x['value']
            p['shares'] += x['shares']
            p['last'] = max(p['last'], x['on'])
        month = [x for x in buys if x['on'] >= days_before(asof, 30) and not x['owner10']]
        by = {w: sum(x['value'] for x in month if x['who'] == w) for w in {x['who'] for x in month}}
        by = {w: v for w, v in by.items() if v >= INSIDER['min_value']}
        if len(by) >= 2:
            clusters.append({'ticker': t, 'n': len(by), 'value': sum(by.values()), 'who': sorted(by, key=lambda w: -by[w])})
    big = sorted((p for p in people.values() if p['value'] >= INSIDER['big_value']), key=lambda p: -p['value'])
    dips = []
    for p in people.values():
        b = bars.get(p['ticker']) or {}
        window = [b[d][3] for d in b if days_before(p['last'], 90) <= d <= p['last']]
        paid = p['price'] = p['value'] / p['shares']
        if window and p['value'] >= INSIDER['min_value'] and min(window) * 0.9 <= paid <= max(window) * 1.1:   # else a split or unit mismatch
            drop = paid / max(window) - 1
            if drop <= -INSIDER['dip']:
                dips.append({**p, 'drop': drop})
    return {'big': big[:20], 'clusters': sorted(clusters, key=lambda c: (-c['n'], -c['value']))[:20],
            'dips': sorted(dips, key=lambda p: p['drop'])[:20], 'covered': len(insiders)}


# ---------------------------------------------------------------- paper book

def run_book(signals, bars, calendar, until=None):
    """Replay from START. Trigger at a close -> buy the next open; close below MA50 -> sell the next
    open; fixed stop at entry - 2.5 ATR. Same-day triggers go strongest 13-week RS first, as live."""
    days = [d for d in calendar if d >= START and (until is None or d <= until)]
    cash, pos, trades, curve, skipped = BOOK['capital'], {}, [], [], []
    equity = cash

    def close_out(t, day, price, cause):
        nonlocal cash
        p = pos.pop(t)
        cash += p['shares'] * price * (1 - BOOK['cost'])
        ret = price * (1 - BOOK['cost']) / (p['entry'] * (1 + BOOK['cost'])) - 1
        trades.append({'ticker': t, 'verdict': p['verdict'], 'into': p['into'], 'out': day, 'entry': p['entry'], 'exit': price,
                       'ret': ret, 'R': ret / p['stop_pct'], 'cause': cause})

    prev = None
    for day in days:
        bar = {t: bars[t].get(day) for t in set(pos) | {s['ticker'] for s in signals} if t in bars}
        full = lambda t: bar.get(t) and bar[t][0] is not None
        for t in [t for t in pos if pos[t]['sell'] and full(t)]:
            close_out(t, day, bar[t][0], 'MA50')
        todays = [s for s in signals if s['trig_on'] == prev]
        for s in sorted(todays, key=lambda s: -s['rs13']):
            t = s['ticker']
            why = ('already held' if t in pos else 'no price' if not full(t) else
                   'no free slot' if len(pos) >= BOOK['slots'] else
                   'sector full' if sum(p['sector'] == s['sector'] for p in pos.values()) >= BOOK['per_sector'] else None)
            if why:
                skipped.append({'ticker': t, 'on': day, 'why': why})
                continue
            o, stop_pct = bar[t][0], BOOK['stop_atr'] * s['atrp'] / 100
            value = min(equity * BOOK['risk'] / stop_pct, equity * BOOK['cap'], cash / (1 + BOOK['cost']))
            if value < 1:   # fully invested
                skipped.append({'ticker': t, 'on': day, 'why': 'no cash'})
                continue
            cash -= value * (1 + BOOK['cost'])
            pos[t] = {'shares': value / o, 'entry': o, 'into': day, 'sector': s['sector'], 'stop_pct': stop_pct,
                      'sell': False, 'mark': o, 'verdict': s['verdict']}
        for t in [t for t in pos if full(t)]:
            stop = pos[t]['entry'] * (1 - pos[t]['stop_pct'])
            if bar[t][1] <= stop:
                close_out(t, day, min(bar[t][0], stop) if pos[t]['into'] != day else stop, 'STOP')
        for t, p in pos.items():
            if bar.get(t):
                p['mark'] = bar[t][2]
                m = ma50(bars[t], day)
                p['sell'] = p['sell'] or (m is not None and p['mark'] < m)
        equity = cash + sum(p['shares'] * p['mark'] for p in pos.values())
        curve.append((day, equity))
        prev = day
    return {'curve': curve, 'trades': trades, 'open': pos, 'cash': cash, 'skipped': skipped}


def stats(book):
    eq = np.array([BOOK['capital']] + [v for _, v in book['curve']])
    r = [t['R'] for t in book['trades']]
    return {'equity': round(float(eq[-1]), 2), 'total_pct': round(float(eq[-1] / BOOK['capital'] - 1) * 100, 2),
            'max_drop_pct': round(float((eq / np.maximum.accumulate(eq) - 1).min()) * 100, 2),
            'closed': len(r), 'open': len(book['open']), 'total_R': round(float(sum(r)), 2),
            'win_pct': round(float(np.mean(np.array(r) > 0)) * 100) if r else None}


def signal_scores(signals, bars, calendar):
    """Every trigger on its own, no slot limits: R so far by label. Less noisy than the books."""
    out = {}
    for s in signals:
        b = run_book([s], bars, calendar)
        if b['trades']:
            r, done = b['trades'][0]['R'], True
        elif b['open']:
            p = b['open'][s['ticker']]
            r, done = (p['mark'] / p['entry'] - 1) / p['stop_pct'], False
        else:
            continue
        g = out.setdefault(s['verdict'], {'n': 0, 'closed': 0, 'total_R': 0.0, 'best_R': -99.0})
        g['n'] += 1
        g['closed'] += done
        g['total_R'] = round(g['total_R'] + r, 2)
        g['best_R'] = round(max(g['best_R'], r), 2)
    return out


# ---------------------------------------------------------------- signal ledger (append-only)

def new_signals(boards, ledger):
    """Triggers published on or after START that are not recorded yet, first sighting wins."""
    seen, out = {(r['ticker'], r['trig_on']) for r in ledger}, []
    for D in boards:
        for x in D['overall']:
            on = x.get('trig_on')
            if x['status'] == 'triggered' and on and on >= START and (x['ticker'], on) not in seen:
                seen.add((x['ticker'], on))
                out.append({**x, 'earnings': board_earnings(x, D['generated'])})
    return sorted(out, key=lambda x: (x['trig_on'], -x['rs13']))


def record(boards, ledger, bars, vols_on, earnings, calendar, now, insiders):
    """Label each new trigger with data up to its trigger close and append it. Rows never change."""
    for x in new_signals(boards, ledger):
        t, on = x['ticker'], x['trig_on']
        if on not in bars.get(t, {}) or on not in calendar:
            print(f'warning: {t} trigger {on} not recorded yet, no price bar; will retry next run')
            continue
        after = [d for d in calendar if d > on]
        late = bool(after) or np.busday_count(on, now.date().isoformat()) > 1 or (
            now.date().isoformat() > on and (now.hour, now.minute) >= (9, 30))
        # once the date may have rolled forward, only the date published with the board is trustworthy
        e = x.get('earnings') if late else (earnings.get(t, (None,))[0] or x.get('earnings'))
        clear = [r for r in ledger if r['verdict'] == 'Clear']
        held = set(run_book(clear, bars, calendar, until=on)['open']) | {r['ticker'] for r in clear if r['trig_on'] == on}
        label, why, _ = verdict(t, on, bars, vols_on(on), e, {h: bars[h] for h in sorted(held)})
        ins = insider_summary(insiders.get(t), on)
        ledger.append({'ticker': t, 'trig_on': on, 'setup': x['setup'], 'sector': x['sector'], 'rs13': x['rs13'],
                       'atrp': x['atrp'], 'trigger': x['trigger'], 'verdict': label,
                       'why': why['avoid'] + why['caution'], 'unchecked': why['unchecked'], 'earnings': e,
                       'blocked': (days_until(e, on) if days_until(e, on) is not None else 999) <= RULES['earnings_days'],
                       'insider_buyers': len(ins['buyers']) if ins else None, 'insider_buy_value': ins['buy_value'] if ins else None,
                       'late': bool(late), 'rules': RULES['version'], 'recorded_at': now.isoformat(timespec='minutes')})
    return ledger


# ---------------------------------------------------------------- cards

def fact_check(x, bars, asof):
    """Board price must equal an actual close between listing and the board date (0.5%), and its MA50
    must match one recomputed for that same day (1%). A mismatch is shown, never silently used."""
    days = [d for d in sorted(bars) if x['listed'] <= d <= asof]
    if not days:
        return False, 'no market data to check against'
    day = min(days, key=lambda d: abs(bars[d][3] / x['price'] - 1))
    gap, m = abs(bars[day][3] / x['price'] - 1), ma50(bars, day)
    if gap > 0.005:
        return False, f'board price {x["price"]:.2f} matches no close since {x["listed"]}'
    if m is None or abs(m / x['ma50'] - 1) > 0.01:
        return False, f'board 50-day average {x["ma50"]:.2f} vs recomputed {m or 0:.2f}'
    return True, f'price and 50-day average match market data for {day}'


def build_cards(D, bars, cross, earnings, held, asof, insiders):
    val = {v['t']: v for k in ('buy', 'watch') for v in D['valuation'][k]}
    live = [x for x in D['overall'] if x['status'] in ('watch', 'triggered')]
    cards = []
    for x in live:
        t = x['ticker']
        b = bars.get(t) or {}
        e, est = earnings.get(t, (board_earnings(x, D['generated']), True))
        label, why, k = verdict(t, asof, bars, cross, e, held)
        ok, fact = fact_check(x, b, D['asof'])
        if not ok and label == 'Clear':
            label = 'Caution'
        if not ok:
            why['caution'].append('data mismatch: ' + fact)
        px = b[max(b)][3] if b else x['price']
        twins = []
        for y in live:
            r = correlation(b, bars.get(y['ticker']) or {}, asof, RULES['corr_days']) if y is not x and b else None
            if r is not None and r >= RULES['corr_max']:
                twins.append((y['ticker'], round(r, 2)))
        good, bad = [], []
        if k:
            (good if k['close'] >= k['ma50'] else bad).append(f'{(k["close"] / k["ma50"] - 1) * 100:+.1f}% vs its 50-day average')
            if k['quintile']:
                (good if k['quintile'] <= 2 else bad if k['quintile'] >= 4 else []).append(
                    f'volatility {k["vol"] * 100:.0f}% a year, {"calmer" if k["quintile"] <= 2 else "rougher"} than most of the S&P 500')
        (good if x['rs13'] > 0 else bad).append(f'{x["rs13"]:+.1f} pts vs world stocks over 13 weeks')
        (good if x['sector_rank'] <= 3 else bad if x['sector_rank'] >= 5 else []).append(f'{x["sector"]} ranks #{x["sector_rank"]} of {len(D["sectors"])} sectors')
        v = val.get(t)
        if v:
            (good if v['mos'] > 0 else bad).append(f'priced {abs(v["mos"]):.0f}% {"below" if v["mos"] > 0 else "above"} your value models ({v["n_models"]} models, {v["conf"]} confidence)')
        ins = insider_summary(insiders.get(t), asof)
        if ins and ins['buyers']:
            good.append(f'{len(ins["buyers"])} insider{"s" * (len(ins["buyers"]) != 1)} bought {money(ins["buy_value"])} in 90 days')
        if twins:
            bad.append('same bet as ' + ', '.join(f'{a} ({r:.2f})' for a, r in twins) + ': own one')
        if x['status'] == 'watch' and px >= x['trigger']:
            bad.append('price is past the trigger, but ACRS has not confirmed it')
        if x['setup'] == 'B' and not D['spy_on']:
            bad.append('Setup B is blocked while SPY is under its 150-day average')
        cards.append({'ticker': t, 'sector': x['sector'], 'setup': x['setup'], 'status': x['status'], 'trig_on': x.get('trig_on'),
                      'verdict': label, 'why': why['avoid'] + why['caution'], 'unchecked': why['unchecked'],
                      'price': round(px, 2), 'trigger': x['trigger'], 'to_go': round((x['trigger'] / px - 1) * 100, 1),
                      'stop': round(x['trigger'] * (1 - BOOK['stop_atr'] * x['atrp'] / 100), 2),
                      'ma50': round(k['ma50'], 2) if k else None, 'quintile': k.get('quintile'),
                      'crash': CRASH_ODDS.get(k.get('quintile')), 'earnings': e if days_until(e, asof) is not None else None,
                      'earnings_est': est, 'good': good, 'bad': bad, 'insiders': ins, 'fact_ok': ok, 'fact': fact})
    order = {'Clear': 0, 'Caution': 1, 'Avoid': 2}
    return sorted(cards, key=lambda c: (order[c['verdict']], abs(c['to_go'])))


# ---------------------------------------------------------------- page

CSS = """
:root{--bg:#0e1117;--panel:#161b24;--line:#232a36;--txt:#dbe2ee;--dim:#8b96a8;--green:#3ecf8e;--red:#f0647a;--amber:#e8b348;--blue:#5aa2f0}
*{box-sizing:border-box;margin:0;padding:0}
body{background:var(--bg);color:var(--txt);font:14px/1.5 -apple-system,'Segoe UI',sans-serif;padding:24px 16px;max-width:1100px;margin:0 auto}
h1{font-size:20px} h2{font-size:15px;margin:28px 0 8px} a{color:var(--blue)} .dim{color:var(--dim)}
.panel,.card{background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px;overflow-x:auto}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:10px;align-items:start}
.top{display:flex;justify-content:space-between;align-items:baseline;gap:8px} .tk{font-size:18px;font-weight:700}
.Clear{color:var(--green)}.Caution{color:var(--amber)}.Avoid{color:var(--red)} .lab{font-weight:700}
dl{display:grid;grid-template-columns:auto auto;gap:2px 12px;margin:8px 0;font-variant-numeric:tabular-nums} dt{color:var(--dim)} dd{text-align:right}
.why{margin:6px 0} ul{list-style:none;font-size:13px} li:before{display:inline-block;width:16px;color:var(--dim)} .g li:before{content:'+'} .b li:before{content:'−'}
.ins{font-size:13px;margin-top:8px} .on{color:var(--blue);font-size:12px} h3{font-size:13px;margin:14px 0 6px;color:var(--dim)} .t td{vertical-align:top} .t th:nth-child(2),.t td:nth-child(2){text-align:left} .t td:last-child{white-space:nowrap}
.fact{font-size:12px;color:var(--dim);margin-top:8px;border-top:1px solid var(--line);padding-top:6px}
.f{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0} button{background:var(--panel);color:var(--txt);border:1px solid var(--line);border-radius:8px;padding:8px 14px;font:inherit;cursor:pointer} button[aria-pressed=true]{border-color:var(--blue);color:var(--blue)}
table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums} th,td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:right} th{color:var(--dim);font-weight:600} th:first-child,td:first-child{text-align:left}
"""


def render(rep):
    e = html.escape
    n = {v: sum(c['verdict'] == v for c in rep['cards']) for v in ('Clear', 'Caution', 'Avoid')}

    def card(c):
        when = 'not checked' if not c['earnings'] else e(c['earnings']) + (' (est.)' if c['earnings_est'] else '')
        crash = f"{c['crash']}%" if c['crash'] else 'not rated'
        why = '; '.join(c['why']) or 'passes all four checks' if not c['unchecked'] else '; '.join(c['why']) or 'passes the checks that could be run'
        li = lambda xs: ''.join(f'<li>{e(x)}</li>' for x in xs)
        state = f"triggered {e(c['trig_on'] or '')}" if c['status'] == 'triggered' else 'waiting'
        return f"""<article class="card" data-v="{c['verdict']}"><div class="top"><span class="tk">{e(c['ticker'])}</span><span class="lab {c['verdict']}">{c['verdict']}</span></div>
<div class="dim">{e(c['sector'])} · Setup {e(c['setup'])} · {state}</div><p class="why">{e(why[0].upper() + why[1:])}.</p>
<dl><dt>Price now</dt><dd>${c['price']:,.2f}</dd><dt>Trigger</dt><dd>${c['trigger']:,.2f} ({c['to_go']:+.1f}%)</dd><dt>Stop if bought at trigger</dt><dd>${c['stop']:,.2f}</dd>
<dt>Sell line (50-day)</dt><dd>{f"${c['ma50']:,.2f}" if c['ma50'] else 'n/a'}</dd><dt>30%+ fall odds, 1 year</dt><dd>{crash}</dd><dt>Next earnings</dt><dd>{when}</dd></dl>
<ul class="g">{li(c['good'])}</ul><ul class="b">{li(c['bad'])}</ul>{insider_line(c)}<p class="fact">{'✓' if c['fact_ok'] else '✗'} {e(c['fact'])}</p></article>"""

    def insider_line(c):
        i = c['insiders']
        if i is None:
            return '<p class="ins">Insiders: no data</p>'
        parts = [f"bought {money(i['buy_value'])} ({', '.join(i['buyers'][:3])}{' and others' if len(i['buyers']) > 3 else ''})" if i['buyers'] else 'no open-market buys',
                 f"sold {money(i['sell_value'])} ({i['sellers']} {'person' if i['sellers'] == 1 else 'people'})" if i['sellers'] else 'no sales']
        h = ''.join(f"<br>{e(x['name'])} {'added' if x['change'] > 0 else 'cut'} {abs(x['change']) * 100:.0f}% (to {x['asof']})" for x in i['holders'])
        return f'<p class="ins"><b>Insiders, 90 days:</b> {e("; ".join(parts))}{"<br><b>Big holders:</b>" + h if h else ""}</p>'

    board = {c['ticker'] for c in rep['cards']}

    def ins_table(head, rows, empty):
        if not rows:
            return f'<div class="panel dim">{empty}</div>'
        return '<div class="panel"><table class="t"><tr>' + ''.join(f'<th>{x}</th>' for x in head) + '</tr>' + ''.join(
            '<tr>' + ''.join(f'<td>{x}</td>' for x in r) + '</tr>' for r in rows) + '</table></div>'

    tk = lambda t: f'<b>{e(t)}</b>' + (' <span class="on">on your board</span>' if t in board else '')
    who = lambda p: e(p['who']) + f'<br><span class="dim">{"Owner of 10%+" if p["owner10"] else e(p["role"])}</span>'
    I = rep['insider_screens']
    ins_html = f'''<h2 id="insiders">Insider buying</h2><p class="dim">Open-market purchases from SEC Form 4 filings, via Yahoo{', with gaps filled from your ACRS2 SEC ledger (filings to ' + rep['sec_ledger_to'] + ')' if rep['sec_ledger_to'] else ''}. {I['covered']} stocks covered. Yahoo misses some filings, so "no buys" is not proof. Share grants and option exercises are left out.
In your ACRS2 test, insider buying did not beat the market reliably, so this never changes a label.</p>
<h3>Biggest buyers, 90 days ($1M+)</h3>{ins_table(['Stock', 'Who', 'Bought', 'Latest'], [[tk(p['ticker']), who(p), f"{money(p['value'])}<br><span class='dim'>at ${p['price']:,.2f}</span>", p['last']] for p in I['big']], 'No purchases of $1M or more.')}
<h3>Several insiders buying at once, 30 days</h3>{ins_table(['Stock', 'Who', 'Insiders', 'Total'], [[tk(c['ticker']), e(', '.join(c['who'][:4])), c['n'], money(c['value'])] for c in I['clusters']], 'No stock has two or more insiders buying this month.')}
<h3>Bought after a drop (20%+ below the 90-day high)</h3>{ins_table(['Stock', 'Who', 'Bought', 'Latest'], [[tk(p['ticker']), who(p), f"{money(p['value'])}<br><span class='dim'>{-p['drop'] * 100:.0f}% below high</span>", p['last']] for p in I['dips']], 'None in the last 90 days.')}'''

    def book_rows():
        keys = [('Value', 'equity', '${:,.0f}'), ('Return', 'total_pct', '{:+.1f}%'), ('Worst drop', 'max_drop_pct', '{:.1f}%'),
                ('Closed trades', 'closed', '{}'), ('Open now', 'open', '{}'), ('Win rate', 'win_pct', '{}%'), ('Total R', 'total_R', '{:+.1f}')]
        cell = lambda b, k, f: '–' if b[k] is None else f.format(b[k])
        return ''.join(f"<tr><td>{l}</td><td>{cell(rep['books']['clear'], k, f)}</td><td>{cell(rep['books']['all'], k, f)}</td></tr>" for l, k, f in keys)

    sig = rep['signals'][-15:][::-1]
    sig_html = ('<div class="panel" style="margin-top:10px"><table><tr><th>Signal</th><th>Triggered</th><th>Label</th><th>Reason</th></tr>' + ''.join(
        f"<tr><td>{e(s['ticker'])}</td><td>{s['trig_on']}</td><td class='{s['verdict']}'>{s['verdict']}</td><td>{e('; '.join(s['why']) or '–')}</td></tr>" for s in sig) + '</table></div>') if sig else \
        f'<p class="dim" style="margin-top:8px">No signals yet. The first trigger dated {START} or later starts both books.</p>'
    sc = rep['scores']
    sc_html = ('<h2>Every signal on its own</h2><div class="panel"><p class="dim">R so far for each label, ignoring slot limits. If Caution and Avoid earn more than Clear, the labels are hurting.</p><table><tr><th>Label</th><th>Signals</th><th>Closed</th><th>Total R</th><th>Best trade</th></tr>' + ''.join(
        f"<tr><td class='{v}'>{v}</td><td>{sc[v]['n']}</td><td>{sc[v]['closed']}</td><td>{sc[v]['total_R']:+.1f}</td><td>{sc[v]['best_R']:+.1f}R</td></tr>" for v in n if v in sc) + '</table></div>') if sc else ''
    held = ', '.join(rep['clear_open']) or 'nothing yet'
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ACRS Pick Cards</title><style>{CSS}</style></head><body>
<p><a href="ACRS_Flow_Report.html">← Flow report</a> · <a href="ACRS_Simulation.html">Simulation</a> · <a href="ACRS_Hidden_Gems.html">Hidden gems</a></p>
<h1>ACRS Pick Cards</h1><p class="nav"><a href="#insiders">Insider buying</a> · <a href="#books">Paper books</a> · <a href="#rules">How labels work</a></p><p class="dim">Prices to {rep['asof']} · board of {rep['board_asof']} · labels are advice on test, not a buy rule</p>
<div class="f" role="group" aria-label="Filter by label"><button aria-pressed="true" data-f="">All {len(rep['cards'])}</button>{''.join(f'<button aria-pressed="false" data-f="{v}">{v} {n[v]}</button>' for v in n)}</div>
<div class="grid">{''.join(card(c) for c in rep['cards'])}</div>
<h2 id="rules">How a label is decided</h2><div class="panel"><p><span class="lab Avoid">Avoid</span>: last close is below the 50-day average, or earnings are within {RULES['earnings_days']} days, when ACRS already blocks entry.</p>
<p><span class="lab Caution">Caution</span>: volatility is in the top fifth of the S&amp;P 500, it moves with a paper holding (correlation {RULES['corr_max']:.2f}+), or the data doesn't match.</p>
<p><span class="lab Clear">Clear</span>: none of those. It does not mean the stock is expected to go up. The + and − lines are context and don't change the label.</p>
<p class="dim">Crash odds come from S&amp;P 500 stocks, 2013–2025 (ACRS2 trial 10). More volatile stocks also returned more, so this is about risk.</p></div>
{ins_html}
<h2 id="books">Paper books</h2><div class="panel"><p class="dim">Two $10,000 books, same triggers, same rules. One buys only Clear names, the other buys every trigger ACRS allows, so neither buys inside the earnings block. Started {START}, judged once on or after {JUDGE_ON}.</p>
<table><tr><th></th><th>Clear only</th><th>Every trigger</th></tr>{book_rows()}</table><p class="dim">SPY over the same days: {rep['spy_pct']:+.1f}%. Clear book holds: {e(held)}.</p></div>{sig_html}{sc_html}
<h2>When the labels would count as useful</h2><div class="panel"><p>Only if both books have 30+ closed trades and the Clear book's worst drop is at least 2 points shallower, with a yearly return no more than 1 point lower. Otherwise the live rules stay as they are.</p>
<p class="dim">Fills: next open after the trigger, {BOOK['cost'] * 1e4:.0f} bps per side, fractional shares, 1% risk, 25% cap, 6 slots, 2 per sector. Prices are dividend-adjusted. Research tooling, not investment advice.</p></div>
<script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>{{document.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));document.querySelectorAll('.card').forEach(c=>c.hidden=b.dataset.f&&c.dataset.v!==b.dataset.f)}})</script>
</body></html>
"""


def main():
    now = datetime.now(NY)
    boards = published_boards()
    D = boards[-1]
    ledger = json.loads(LEDGER.read_text()) if LEDGER.exists() else []
    live = [x['ticker'] for x in D['overall'] if x['status'] in ('watch', 'triggered')]
    fresh = [x['ticker'] for x in new_signals(boards, ledger)]
    s = session()
    members = sp500(s)
    crumb = yahoo_auth(s)
    if not crumb:
        raise SystemExit('Yahoo sign-in refused; nothing written. Run again in a few minutes, missed signals are picked up.')
    earnings = fetch_earnings(s, crumb, sorted({*live, *fresh}))
    insiders = fetch_insiders(s, crumb, sorted({*live, *fresh, *members}))
    if len(insiders) < 0.9 * len(members):
        raise SystemExit(f'insider data loaded for only {len(insiders)} stocks; nothing written. Run again in a few minutes.')
    bars = fetch_all(s, sorted({'SPY', *live, *fresh, *members, *(r['ticker'] for r in ledger)}))
    sec_to = add_sec(insiders, sec_ledger())
    if not bars['SPY']:
        raise SystemExit('no SPY prices; nothing written')
    missing = [t for t, b in bars.items() if not b]
    if missing:
        print('warning: no prices for', ', '.join(missing))
    calendar = sorted(d for d, b in bars['SPY'].items() if b[0] is not None)   # complete sessions
    seen_days = sorted(bars['SPY'])                                           # may add a close-only newest day
    asof = seen_days[-1]
    cache = {}

    def vols_on(day):
        if day not in cache:
            cache[day] = [v for v in (vol63(bars[t], day) for t in members) if v]
        return cache[day]

    ledger = record(boards, ledger, bars, vols_on, earnings, calendar, now, insiders)
    allowed = [r for r in ledger if not r['blocked']]
    clear = [r for r in allowed if r['verdict'] == 'Clear']
    b_all, b_clear = run_book(allowed, bars, calendar), run_book(clear, bars, calendar)
    base = [d for d in calendar if d < START][-1]
    rep = {'generated': datetime.now(timezone.utc).isoformat(timespec='minutes'), 'asof': asof, 'board_asof': D['asof'],
           'rules': RULES, 'book_rules': BOOK, 'start': START, 'judge_on': JUDGE_ON,
           'cards': build_cards(D, bars, vols_on(asof), earnings, {t: bars[t] for t in b_clear['open']}, asof, insiders),
           'sec_ledger_to': sec_to, 'insider_screens': insider_screens(insiders, bars, asof),
           'books': {'clear': stats(b_clear), 'all': stats(b_all)}, 'clear_open': sorted(b_clear['open']),
           'trades': {'clear': b_clear['trades'], 'all': b_all['trades']},
           'curves': {'clear': b_clear['curve'], 'all': b_all['curve']},
           'spy_pct': round((bars['SPY'][calendar[-1]][2] / bars['SPY'][base][2] - 1) * 100, 2),
           'scores': signal_scores(allowed, bars, calendar), 'signals': ledger}
    LEDGER.write_text(json.dumps(ledger, indent=1) + '\n')
    (HERE / 'pick_cards.json').write_text(json.dumps({k: v for k, v in rep.items() if k != 'signals'}, indent=1) + '\n')
    (ROOT / 'ACRS_Pick_Cards.html').write_text(render(rep), encoding='utf-8')
    count = {v: sum(c['verdict'] == v for c in rep['cards']) for v in ('Clear', 'Caution', 'Avoid')}
    print(f"prices to {asof}: {len(rep['cards'])} cards {count}, {len(ledger)} signals recorded, "
          f"{sum(not c['fact_ok'] for c in rep['cards'])} data mismatches, "
          f"{sum(c['earnings'] is None for c in rep['cards'])} without an earnings date, insiders for {len(insiders)} stocks")


if __name__ == '__main__':
    main()
