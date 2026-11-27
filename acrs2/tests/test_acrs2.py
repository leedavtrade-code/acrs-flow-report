import unittest

import numpy as np
import pandas as pd

from acrs2 import data, engine, stats
from acrs2.config import DEFENSIVE, Params


def flat_panel(n=300, tickers=("A", "B"), price=100.0):
    idx = pd.bdate_range("2020-01-01", periods=n)
    C = pd.DataFrame(price, index=idx, columns=list(tickers))
    O = C.copy()
    cash = pd.Series(0.0, index=idx)
    return O, C, cash


class Selection(unittest.TestCase):
    def test_buffer_keeps_incumbent_and_fills_to_k(self):
        score = pd.Series({"A": 5, "B": 4, "C": 3, "D": 2, "E": 1})
        elig = pd.Series(True, index=score.index)
        picks, _ = engine.select(["D"], score, elig, k=2, buffer=2)   # D ranks 4 <= 2+2
        self.assertEqual(set(picks), {"A", "D"})

    def test_incumbent_outside_buffer_is_dropped(self):
        score = pd.Series({"A": 5, "B": 4, "C": 3, "D": 2, "E": 1})
        elig = pd.Series(True, index=score.index)
        picks, _ = engine.select(["E"], score, elig, k=2, buffer=2)   # E ranks 5 > 4
        self.assertEqual(picks, ["A", "B"])

    def test_ineligible_never_picked(self):
        score = pd.Series({"A": 5, "B": 4, "C": 3})
        elig = pd.Series({"A": False, "B": True, "C": True})
        picks, _ = engine.select(["A"], score, elig, k=2, buffer=5)
        self.assertEqual(picks, ["B", "C"])


class Sizing(unittest.TestCase):
    def test_vol_cap_and_defensive(self):
        vol = pd.Series({"A": 0.24, "B": 0.10})
        w = engine.target_weights(["A", "B"], vol, k=2, target_vol=0.12, defensive_ok=True)
        self.assertAlmostEqual(w["A"], 0.25)
        self.assertAlmostEqual(w["B"], 0.5)
        self.assertAlmostEqual(w[DEFENSIVE], 0.25)
        w2 = engine.target_weights(["A", "B"], vol, k=2, target_vol=0.12, defensive_ok=False)
        self.assertNotIn(DEFENSIVE, w2)
        self.assertLessEqual(sum(w2.values()), 1.0)


class Backtest(unittest.TestCase):
    def test_overnight_gap_after_signal_is_not_captured(self):
        O, C, cash = flat_panel()
        d = C.index[100]
        nxt = C.index[101]
        C.loc[nxt:, "A"] = 200.0
        O.loc[nxt:, "A"] = 200.0          # the jump happens at the open after the signal
        r = engine.backtest(O, C, cash, engine.fixed_policy({"A": 1.0}), [d], cost_bps=0, start=d)
        self.assertAlmostEqual(r["nav"].iloc[-1], 1.0, places=9)

    def test_move_after_fill_is_captured(self):
        O, C, cash = flat_panel()
        d = C.index[100]
        nxt = C.index[101]
        C.loc[nxt:, "A"] = 110.0          # fill at open 100, close at 110
        r = engine.backtest(O, C, cash, engine.fixed_policy({"A": 1.0}), [d], cost_bps=0, start=d)
        self.assertAlmostEqual(r["nav"].iloc[-1], 1.1, places=9)

    def test_costs_charged_on_turnover(self):
        O, C, cash = flat_panel()
        d = C.index[100]
        r = engine.backtest(O, C, cash, engine.fixed_policy({"A": 1.0}), [d], cost_bps=100, start=d)
        self.assertAlmostEqual(r["nav"].iloc[-1], 0.99, places=6)

    def test_cash_accrues(self):
        O, C, cash = flat_panel()
        cash[:] = 0.0001
        d = C.index[0]
        r = engine.backtest(O, C, cash, engine.fixed_policy({}), [d], cost_bps=0, start=d)
        self.assertAlmostEqual(r["nav"].iloc[-1], 1.0001 ** (len(C) - 1), places=9)


class NoLookAhead(unittest.TestCase):
    def test_signal_unchanged_by_future_data(self):
        rng = np.random.default_rng(0)
        idx = pd.bdate_range("2015-01-01", periods=700)
        C = pd.DataFrame(np.exp(np.cumsum(rng.normal(0, 0.01, (700, 3)), axis=0)) * 100,
                         index=idx, columns=["A", "B", "C"])
        cash = pd.Series(0.0, index=idx)
        t = idx[500]
        s1 = engine.signals(C, cash, Params())
        C2 = C.copy()
        C2.loc[idx[501]:] *= 3.0
        s2 = engine.signals(C2, cash, Params())
        for k in ("score", "eligible", "vol"):
            pd.testing.assert_series_equal(s1[k].loc[t], s2[k].loc[t])


class Stats(unittest.TestCase):
    def test_bootstrap_identical_is_zero(self):
        idx = pd.bdate_range("2020-01-01", periods=600)
        nav = pd.Series(np.exp(np.cumsum(np.random.default_rng(1).normal(0, 0.01, 600))), index=idx)
        b = stats.bootstrap_excess(nav, nav, reps=200)
        self.assertAlmostEqual(b["point"], 0.0)
        self.assertAlmostEqual(b["p95"], 0.0)

    def test_dsr_drops_with_more_trials(self):
        r = np.random.default_rng(2).normal(0.001, 0.01, 3000)
        trials = np.random.default_rng(3).normal(0.03, 0.01, 50)
        one = stats.deflated_sharpe(r, trials, n_trials=1)["dsr"]
        many = stats.deflated_sharpe(r, trials, n_trials=500)["dsr"]
        self.assertGreater(one, many)
        self.assertGreater(one, 0.9)


class Data(unittest.TestCase):
    def test_partial_bar_dropped_before_close(self):
        idx = pd.DatetimeIndex(["2026-11-24", "2026-11-25", "2026-11-27"])
        before = pd.Timestamp("2026-11-27 10:00", tz="America/New_York")
        after = pd.Timestamp("2026-11-27 17:00", tz="America/New_York")
        self.assertEqual(len(data.completed_sessions(idx, before)), 2)
        self.assertEqual(len(data.completed_sessions(idx, after)), 3)


if __name__ == "__main__":
    unittest.main()
