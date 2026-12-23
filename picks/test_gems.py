"""python -m unittest picks/test_gems.py   (synthetic data, no network)"""
import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gems as G  # noqa: E402

DAYS = [str(d) for d in np.arange('2026-01-01', '2027-01-01', dtype='datetime64[D]') if np.is_busday(d)]
ASOF = '2026-12-22'
_c = 10 * np.exp(np.cumsum(np.random.default_rng(1).normal(0.0005, 0.01, len(DAYS))))
BARS = {d: (c, c, c, c) for d, c in zip(DAYS, map(float, _c))}


def buy(who='A', value=300e3, on='2026-12-01', price=None, kind='Purchase', role='Director'):
    price = price or BARS[on][3]
    return {'startDate': {'fmt': on}, 'filerName': who, 'filerRelation': role, 'value': {'raw': value}, 'shares': {'raw': value / price},
            'transactionText': f'{kind} at price {price} per share.'}


def stock(trades, **over):
    f = {'numberOfAnalystOpinions': {'raw': 2}, 'totalRevenue': {'raw': 1e9}, 'operatingCashflow': {'raw': 1e8}, 'financialCurrency': 'USD',
         'freeCashflow': {'raw': 1e8}, 'revenueGrowth': {'raw': .2}, 'debtToEquity': {'raw': 10}}
    f.update(over)
    return {'insiderTransactions': {'transactions': trades}, 'financialData': f, 'defaultKeyStatistics': {'netIncomeToCommon': {'raw': 5e7}}}


def run(trades, bars=BARS, **over):
    return G.evaluate({'symbol': 'X', 'marketCap': 1e9}, stock(trades, **over), bars, ASOF)


class Gates(unittest.TestCase):
    def test_one_large_or_two_smaller_buyers(self):
        self.assertIsNotNone(run([buy()]))
        self.assertIsNone(run([buy(value=100e3)]))
        self.assertIsNotNone(run([buy(value=30e3), buy('B', 31e3)]))

    def test_net_sellers_fail(self):
        self.assertIsNone(run([buy(), buy('B', 400e3, kind='Sale')]))

    def test_off_market_and_old_buys_do_not_count(self):
        self.assertIsNone(run([buy(price=BARS['2026-12-01'][3] * 0.7)]))
        self.assertIsNone(run([buy(on='2026-08-03')]))

    def test_ten_percent_owner_is_not_an_insider_case(self):
        self.assertIsNone(run([buy(role='Beneficial Owner of more than 10% of a Class of Security')]))

    def test_company_buyers_and_funds_fail(self):
        for name in ('Global Gp, L.L.C.', 'Smith Family Trust', 'Acme Capital Partners LP'):
            self.assertIsNone(run([buy(name)]), name)
        self.assertIsNotNone(run([buy('Corporan Trustin')]))
        v = stock([buy()])
        v['assetProfile'] = {'industry': 'Asset Management'}
        self.assertIsNone(G.evaluate({'symbol': 'X', 'marketCap': 1e9}, v, BARS, ASOF))

    def test_well_covered_unprofitable_or_new_listings_fail(self):
        self.assertIsNone(run([buy()], numberOfAnalystOpinions={'raw': 7}))
        self.assertIsNone(run([buy()], operatingCashflow={'raw': -1}))
        self.assertIsNone(run([buy()], bars={d: BARS[d] for d in DAYS[-150:]}))

    def test_missing_profit_figure_fails(self):
        v = stock([buy()])
        v['defaultKeyStatistics'] = {}
        self.assertIsNone(G.evaluate({'symbol': 'X', 'marketCap': 1e9}, v, BARS, ASOF))


class Score(unittest.TestCase):
    def named(self, r):
        return {n: ok for n, ok, _ in r['checks']}

    def test_points(self):
        r = run([buy(value=2e6, role='Chief Executive Officer'), buy('B', 50e3, on='2026-12-10')])
        n = self.named(r)
        self.assertEqual(len(n), 9)
        self.assertTrue(n['Several insiders within 30 days'] and n['Seven-figure buying'] and n['CEO or CFO is buying'])
        self.assertEqual(r['score'], sum(v is True for v in n.values()))

    def test_far_apart_buys_are_not_together(self):
        self.assertFalse(self.named(run([buy(on='2026-10-01'), buy('B', on='2026-12-10')]))['Several insiders within 30 days'])

    def test_implausible_cash_yield_is_no_data(self):
        self.assertIsNone(self.named(run([buy()], freeCashflow={'raw': 9e8}))['Free cash flow yield 5%+'])

    def test_foreign_currency_gives_no_cash_yield_point(self):
        self.assertIsNone(self.named(run([buy()], financialCurrency='CNY'))['Free cash flow yield 5%+'])


class Record(unittest.TestCase):
    row = {'ticker': 'X', 'score': 5, 'price': 10}

    def test_no_repeat_until_the_window_has_passed(self):
        rec = G.add_to_record([], [self.row], DAYS[0], DAYS)
        G.add_to_record(rec, [self.row], DAYS[125], DAYS)
        self.assertEqual(len(rec), 1)
        G.add_to_record(rec, [self.row], DAYS[126], DAYS)
        self.assertEqual(len(rec), 2)

    def test_outcome_starts_after_listing_and_keeps_delisted_losers(self):
        flat = {d: (1, 1, 1., 1) for d in DAYS}
        px = {d: (1, 1, 100. if i <= 1 else 50., 1) for i, d in enumerate(DAYS) if i < 10}      # halves on day 2, then vanishes
        o = G.outcomes([{'ticker': 'X', 'on': DAYS[0], 'gem': True}], {'X': px, 'IWM': flat}, DAYS)[0]
        self.assertAlmostEqual(o[21], -0.5)
        self.assertAlmostEqual(o[63], -0.5)
        self.assertIsNone(G.outcomes([{'ticker': 'X', 'on': DAYS[-5], 'gem': True}], {'X': flat, 'IWM': flat}, DAYS)[0][21])


if __name__ == '__main__':
    unittest.main()
