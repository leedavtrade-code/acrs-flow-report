"""python -m unittest picks/test_pick_cards.py   (synthetic data, no network)"""
import copy
import sys
import unittest
from datetime import datetime
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import pick_cards as P  # noqa: E402

DAYS = [str(d) for d in np.arange('2026-06-01', '2027-02-27', dtype='datetime64[D]') if np.is_busday(d)]
I0 = DAYS.index(P.START)


def series(fn):
    """bars from a close function; open = close, low 0.1% under."""
    return {d: (fn(i), fn(i) * 0.999, fn(i), fn(i)) for i, d in enumerate(DAYS)}


def noisy(seed, vol=0.01, drift=0.001):
    r = np.random.default_rng(seed).normal(drift, vol, len(DAYS))
    c = 100 * np.exp(np.cumsum(r))
    return series(lambda i: float(c[i]))


def sig(t, i=I0, sector='Tech', rs=10.0, verdict='Clear', atrp=2.0):
    return {'ticker': t, 'trig_on': DAYS[i], 'sector': sector, 'rs13': rs, 'atrp': atrp, 'verdict': verdict}


up = series(lambda i: 100 + i)


class Book(unittest.TestCase):
    def test_buys_the_next_open_not_the_trigger_day(self):
        b = P.run_book([sig('A')], {'A': up}, DAYS)
        p = b['open']['A']
        self.assertEqual(p['into'], DAYS[I0 + 1])
        self.assertEqual(p['entry'], 100 + I0 + 1)

    def test_size_is_one_percent_risk_capped_at_25(self):
        b = P.run_book([sig('A', atrp=4.0), sig('B', atrp=0.4)], {'A': up, 'B': up}, DAYS, until=DAYS[I0 + 1])
        value = {t: p['shares'] * p['entry'] for t, p in b['open'].items()}
        self.assertAlmostEqual(value['A'], 1000)      # $100 risk / 10% stop
        self.assertAlmostEqual(value['B'], 2500)      # 1% stop would want $10,000

    def test_close_under_ma50_sells_the_next_open(self):
        j = I0 + 10
        bars = series(lambda i: 100 + i if i < j else 100 + j - 20)
        b = P.run_book([sig('A', atrp=20)], {'A': bars}, DAYS)
        self.assertEqual([(t['cause'], t['out']) for t in b['trades']],
                         [('MA50', DAYS[next(k for k in range(j, len(DAYS)) if P.closes(bars, DAYS[k])[-1] < P.ma50(bars, DAYS[k])) + 1])])

    def test_gap_through_the_stop_fills_at_the_open(self):
        bars = dict(up)
        for k in range(I0 + 5, len(DAYS)):
            bars[DAYS[k]] = (150., 149., 200., 200.)
        t = P.run_book([sig('A')], {'A': bars}, DAYS)['trades'][0]
        self.assertEqual((t['cause'], t['exit'], t['out']), ('STOP', 150., DAYS[I0 + 5]))
        self.assertLess(t['R'], -1)

    def test_slots_sector_limit_and_strongest_first(self):
        sigs = [sig(f'S{k}', sector=f'sec{k // 3}', rs=k, atrp=4.0) for k in range(12)]
        b = P.run_book(sigs, {s['ticker']: up for s in sigs}, DAYS, until=DAYS[I0 + 1])
        self.assertEqual(sorted(b['open']), sorted(['S11', 'S10', 'S8', 'S7', 'S5', 'S4']))

    def test_never_spends_more_than_it_has(self):
        sigs = [sig(f'S{k}', sector=str(k), atrp=0.2) for k in range(6)]
        b = P.run_book(sigs, {s['ticker']: up for s in sigs}, DAYS, until=DAYS[I0 + 1])
        self.assertGreaterEqual(b['cash'], -1e-9)

    def test_replay_does_not_use_the_future(self):
        sigs = [sig('A'), sig('B', I0 + 4)]
        cut = DAYS[I0 + 20]
        bars = {'A': noisy(1), 'B': noisy(2)}
        short = {t: {d: v for d, v in b.items() if d <= cut} for t, b in bars.items()}
        self.assertEqual(P.run_book(sigs, bars, DAYS, until=cut)['curve'],
                         P.run_book(sigs, short, [d for d in DAYS if d <= cut])['curve'])


class Label(unittest.TestCase):
    cross = list(np.linspace(0.05, 0.60, 500))
    asof = DAYS[I0]

    def label(self, bars, earnings='2027-06-01', held=None):
        return P.verdict('A', self.asof, {'A': bars}, self.cross, earnings, held or {})[0]

    def test_clear(self):
        self.assertEqual(self.label(up), 'Clear')

    def test_below_ma50_is_avoid(self):
        self.assertEqual(self.label(series(lambda i: 500 - i)), 'Avoid')

    def test_earnings_window(self):
        self.assertEqual(self.label(up, P.days_before(self.asof, -14)), 'Avoid')
        self.assertEqual(self.label(up, P.days_before(self.asof, -15)), 'Clear')

    def test_unknown_earnings_is_reported(self):
        for bad in (None, '', 'unknown', '2020-01-01'):
            self.assertEqual(P.verdict('A', self.asof, {'A': up}, self.cross, bad, {})[1]['unchecked'], ['earnings date'])

    def test_high_volatility_is_caution(self):
        self.assertEqual(self.label(noisy(3, vol=0.05, drift=0.01)), 'Caution')

    def test_duplicate_of_a_holding_is_caution(self):
        a = noisy(4, drift=0.004)
        self.assertEqual(self.label(a), 'Clear')
        self.assertEqual(self.label(a, held={'TWIN': a}), 'Caution')

    def test_missing_prices_are_never_clear(self):
        self.assertEqual(self.label({}), 'Caution')


class Ledger(unittest.TestCase):
    def board(self, on, ticker='A', earnings=None):
        return {'generated': on + ' 18:00', 'overall': [{'ticker': ticker, 'status': 'triggered', 'trig_on': on, 'setup': 'C', 'sector': 'Tech', 'rs13': 5.0,
                             'atrp': 2.0, 'trigger': 1.0, 'earnings': earnings}]}

    def test_only_from_start_once_and_never_rewritten(self):
        ledger, bars = [], {'A': up}
        now = datetime(2026, 12, 23, 18, 0, tzinfo=P.NY)
        cal = DAYS[:I0 + 1]
        args = (bars, lambda d: Label.cross, {'A': ('2027-06-01', True)}, cal, now, {})
        P.record([self.board(DAYS[I0 - 1])], ledger, *args)
        self.assertEqual(ledger, [])
        P.record([self.board(P.START), self.board(P.START)], ledger, *args)
        self.assertEqual(len(ledger), 1)
        self.assertFalse(ledger[0]['late'])
        before = copy.deepcopy(ledger)
        P.record([self.board(P.START)], ledger, bars, lambda d: Label.cross, {'A': (P.START, True)}, DAYS, now, {})
        self.assertEqual(ledger, before)

    def test_board_warning_blocks_both_books(self):
        for text, blocked in (('⚠ earnings in 14d — §9 blocks entry', True), ('2027-02-02', False)):
            ledger = []
            P.record([self.board(P.START, earnings=text)], ledger, {'A': up}, lambda d: Label.cross, {}, DAYS,
                     datetime(2027, 1, 20, 18, 0, tzinfo=P.NY), {})
            self.assertEqual((ledger[0]['blocked'], ledger[0]['verdict']), (blocked, 'Avoid' if blocked else 'Clear'))

    def test_late_record_ignores_a_rolled_earnings_date(self):
        ledger = []
        P.record([self.board(P.START)], ledger, {'A': up}, lambda d: Label.cross, {'A': ('2027-06-01', True)}, DAYS,
                 datetime(2027, 1, 20, 18, 0, tzinfo=P.NY), {})
        self.assertTrue(ledger[0]['late'])
        self.assertEqual(ledger[0]['unchecked'], ['earnings date'])


class Feeds(unittest.TestCase):
    def chart(self, close, now):
        ts = [int(datetime(2026, 12, d, 9, 30, tzinfo=P.NY).timestamp()) for d in (21, 22)]
        return P.parse_chart({'timestamp': ts, 'meta': {'regularMarketTime': ts[1] + 23000, 'regularMarketPrice': 12.0},
                              'indicators': {'quote': [{'open': [10., close], 'low': [9., close], 'close': [10., close]}],
                                             'adjclose': [{'adjclose': [5., close]}]}}, now)

    def test_blank_last_bar_uses_quote_and_blocks_fills(self):
        b = self.chart(None, datetime(2026, 12, 22, 20, 0, tzinfo=P.NY))
        self.assertEqual(b['2026-12-22'], (None, None, 12.0, 12.0))
        self.assertEqual(b['2026-12-21'], (5.0, 4.5, 5.0, 10.0))

    def test_unfinished_session_is_dropped(self):
        self.assertNotIn('2026-12-22', self.chart(11., datetime(2026, 12, 22, 11, 0, tzinfo=P.NY)))

    def insider(self, who, text, value, shares, role='Director', on='2026-12-10'):
        return {'startDate': {'fmt': on}, 'filerName': who, 'filerRelation': role, 'transactionText': text,
                'value': {'raw': value}, 'shares': {'raw': shares}}

    def test_only_open_market_trades_and_no_double_count(self):
        own = 'Beneficial Owner of more than 10% of a Class of Security'
        r = P.parse_insiders({'insiderTransactions': {'transactions': [
            self.insider('A', 'Purchase at price 10 per share.', 1000000, 100000), self.insider('TRUST', 'Purchase at price 10 per share.', 1000000, 100000, own),
            self.insider('B', 'Stock Award(Grant) at price 10 per share.', 500, 50), self.insider('C', 'Sale at price 10 per share.', 500, 50),
            self.insider('D', '', None, 50)]}})
        self.assertEqual([(t['who'], t['kind']) for t in sorted(r['trades'], key=lambda t: t['who'])], [('A', 'buy'), ('C', 'sell')])

    def test_sec_ledger_fills_a_gap_without_double_counting(self):
        head = 'filed,ticker,owner,role,trans_date,shares,price,value\n'
        def yahoo():
            return {'X': P.parse_insiders({'insiderTransactions': {'transactions': [self.insider('DOE JANE Q', 'Purchase at price 10 per share.', 1000, 100)]}})}
        same, gap = yahoo(), yahoo()
        P.add_sec(same, head + '2026-12-11,X,Doe Jane,Director,2026-12-10,100,10,1000\n')
        self.assertEqual(sum(t['value'] for t in same['X']['trades']), 1000)
        P.add_sec(gap, head + '2026-12-11,X,Doe Jane,Director,2026-12-10,100,10,1000\n2026-12-11,X,Doe Jane,Director,2026-12-10,900,10,9000\n')
        self.assertEqual(sum(t['value'] for t in gap['X']['trades']), 10000)

    def test_cluster_needs_two_people_and_real_money(self):
        def info(*v):
            return P.parse_insiders({'insiderTransactions': {'transactions': [
                self.insider(f'P{k}', 'Purchase at price 10 per share.', x, x / 10) for k, x in enumerate(v)]}})
        s = P.insider_screens({'X': info(50000, 60000), 'Y': info(50000, 200)}, {}, '2026-12-22')
        self.assertEqual([c['ticker'] for c in s['clusters']], ['X'])


if __name__ == '__main__':
    unittest.main()
