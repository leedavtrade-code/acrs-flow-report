import unittest
from datetime import date

import pandas as pd

from acrs2.stocks import fundamentals as F, screen


def q(start, end, val, filed, form="10-Q"):
    return [start, end, val, filed, form]


def company(eps_q, filed_lag_days=30):
    """Quarterly EPS rows for consecutive calendar quarters starting 2021Q1."""
    rows = []
    starts = pd.date_range("2021-01-01", periods=len(eps_q), freq="QS")
    for s, v in zip(starts, eps_q):
        e = (s + pd.offsets.QuarterEnd(0))
        filed = (e + pd.Timedelta(days=filed_lag_days)).date().isoformat()
        rows.append(q(s.date().isoformat(), e.date().isoformat(), v, filed))
    return rows


class PointInTime(unittest.TestCase):
    def test_restatement_filed_later_is_ignored(self):
        facts = {"eps": {"EarningsPerShareDiluted": [
            q("2024-01-01", "2024-03-31", 1.0, "2024-04-30"),
            q("2024-01-01", "2024-03-31", 0.5, "2025-04-30"),   # restated a year later
        ]}}
        before = F.quarterly(facts, "eps", date(2024, 12, 31))
        after = F.quarterly(facts, "eps", date(2025, 6, 1))
        self.assertEqual(before[-1][1], 1.0)
        self.assertEqual(after[-1][1], 0.5)

    def test_unfiled_quarter_invisible(self):
        facts = {"eps": {"EarningsPerShareDiluted": company([1, 1, 1, 1, 2])}}
        # Q1 2022 ends 2022-03-31, filed 2022-04-30
        self.assertEqual(F.ttm(facts, "eps", date(2022, 4, 29))[1], 4)
        self.assertEqual(F.ttm(facts, "eps", date(2022, 4, 30))[1], 5)

    def test_q4_derived_from_annual(self):
        rows = [q("2023-01-01", "2023-03-31", 1, "2023-04-30"),
                q("2023-04-01", "2023-06-30", 1, "2023-07-30"),
                q("2023-07-01", "2023-09-30", 1, "2023-10-30"),
                q("2023-01-01", "2023-12-31", 5, "2024-02-15", "10-K")]
        facts = {"eps": {"EarningsPerShareDiluted": rows}}
        qs = F.quarterly(facts, "eps", date(2024, 3, 1))
        self.assertEqual(len(qs), 4)
        self.assertAlmostEqual(qs[-1][1], 2)
        self.assertAlmostEqual(F.ttm(facts, "eps", date(2024, 3, 1))[1], 5)

    def test_multiclass_cover_shares_summed(self):
        facts = {"shares_out": {"dei:EntityCommonStockSharesOutstanding": [
            [None, "2024-04-20", 100, "2024-04-25", "10-Q"],
            [None, "2024-04-20", 50, "2024-04-25", "10-Q"]]}}
        self.assertEqual(F.instant(facts, "shares_out", date(2024, 5, 1))[1], 150)


class Adjustments(unittest.TestCase):
    def test_quarters_from_year_to_date(self):
        rows = [q("2025-01-01", "2025-03-31", 1, "2025-04-30"),
                q("2025-01-01", "2025-06-30", 3, "2025-07-30"),       # H1 only
                q("2025-01-01", "2025-09-30", 6, "2025-10-30"),       # 9M only
                q("2025-01-01", "2025-12-31", 10, "2026-02-15", "10-K")]
        facts = {"eps": {"EarningsPerShareDiluted": rows}}
        vals = [v for _, v in F.quarterly(facts, "eps", date(2026, 3, 1))]
        self.assertEqual(vals, [1, 2, 3, 4])
        self.assertEqual(F.ttm(facts, "eps", date(2026, 3, 1))[1], 10)

    def test_split_after_filing_is_applied(self):
        facts = {"eps": {"EarningsPerShareDiluted": company([1, 1, 1, 1])},
                 "_splits": [(date(2022, 2, 15), 4.0)]}
        # before the split: pre-split EPS; after it: restated to the new share basis
        self.assertEqual(F.ttm(facts, "eps", date(2022, 2, 14))[1], 4)
        self.assertEqual(F.ttm(facts, "eps", date(2022, 3, 1))[1], 1)

    def test_split_before_filing_not_applied_twice(self):
        rows = company([1, 1, 1, 1], filed_lag_days=400)    # filed after the split, already restated
        facts = {"eps": {"EarningsPerShareDiluted": rows}, "_splits": [(date(2022, 1, 15), 4.0)]}
        self.assertEqual(F.ttm(facts, "eps", date(2023, 3, 1))[1], 4)

    def test_eps_derived_when_no_eps_tag(self):
        ni = company([100, 100, 100, 100])
        sh = company([50, 50, 50, 50])
        facts = {"facts": {"net_income": {"NetIncomeLoss": ni},
                           "shares_diluted": {"WeightedAverageNumberOfDilutedSharesOutstanding": sh}}}
        m = F.metrics(facts, 40.0, date(2022, 3, 1))
        self.assertTrue(m["eps_derived"])
        self.assertAlmostEqual(m["eps"], 8.0)
        self.assertAlmostEqual(m["pe"], 5.0)


class Shares(unittest.TestCase):
    def test_ytd_share_averages_not_differenced(self):
        rows = [q("2025-01-01", "2025-03-31", 100, "2025-04-30"),
                q("2025-01-01", "2025-06-30", 99, "2025-07-30"),
                q("2025-04-01", "2025-06-30", 98, "2025-07-30")]
        facts = {"shares_diluted": {"WeightedAverageNumberOfDilutedSharesOutstanding": rows}}
        self.assertEqual(F.share_counts(facts, date(2025, 8, 1)), [(date(2025, 3, 31), 100), (date(2025, 6, 30), 98)])


class Ratios(unittest.TestCase):
    def test_pe_peg_pegy(self):
        # TTM EPS 1.0 three years before, 2.0 now -> CAGR 26%; price 50 -> P/E 25
        eps = [0.25] * 4 + [0.3] * 4 + [0.4] * 4 + [0.5] * 4
        facts = {"facts": {
            "eps": {"EarningsPerShareDiluted": company(eps)},
            "dps": {"CommonStockDividendsPerShareDeclared": company([0.25] * 16)},
        }}
        m = F.metrics(facts, 50.0, date(2025, 3, 1))
        self.assertAlmostEqual(m["eps"], 2.0)
        self.assertAlmostEqual(m["pe"], 25.0)
        g = 2 ** (1 / 3) - 1
        self.assertAlmostEqual(m["eps_g3"], g, places=6)
        self.assertAlmostEqual(m["div_yield"], 0.02)
        self.assertAlmostEqual(m["peg"], 25 / (g * 100), places=6)
        self.assertAlmostEqual(m["pegy"], 25 / (g * 100 + 2), places=6)

    def test_growth_cap_in_peg(self):
        eps = [0.01] * 4 + [0.3] * 4 + [0.4] * 4 + [0.5] * 4     # tiny base year
        facts = {"facts": {"eps": {"EarningsPerShareDiluted": company(eps)}}}
        m = F.metrics(facts, 50.0, date(2025, 3, 1))
        self.assertGreater(m["eps_g3"], 0.5)          # raw CAGR ~268%, above the cap
        self.assertAlmostEqual(m["peg"], 25 / 50, places=6)

    def test_no_pe_when_loss(self):
        facts = {"facts": {"eps": {"EarningsPerShareDiluted": company([-0.1] * 8)}}}
        m = F.metrics(facts, 10.0, date(2023, 3, 1))
        self.assertIsNone(m["pe"])
        self.assertIsNone(m["pegy"])


class Scoring(unittest.TestCase):
    def test_sector_relative_ranks(self):
        rows = []
        for sec_, base in [("A", 0.01), ("B", 0.10)]:
            for i in range(6):
                rows.append({"sector": sec_, "earn_yield": base + i * 0.001, "fcf_yield": base + i * 0.001,
                             "ev_ebit": None, "pegy": None, "pb": None, "roe": .1, "op_margin": .1, "net_margin": .1,
                             "fscore": 5, "debt_equity": 1, "accruals": 0, "eps_g3": .1, "rev_g3": .1, "rev_g1": .1,
                             "eps_g1": .1, "r12_1": .1, "rs6_sector": 0, "vs_sma200": 0})
        df = screen.score(pd.DataFrame(rows))
        # the cheapest name in the expensive sector ranks as high as the cheapest in the cheap one
        top = df.groupby("sector")["value"].max()
        self.assertAlmostEqual(top["A"], top["B"])


if __name__ == "__main__":
    unittest.main()


class CrashRisk(unittest.TestCase):
    def test_quintile_mapping_and_size(self):
        import numpy as np
        from acrs2.stocks.crash import OUT
        if not OUT.exists():
            self.skipTest("calibration not built")
        df = pd.DataFrame({"vol": np.linspace(0.1, 0.6, 50)})
        out = screen.add_crash_risk(df)
        self.assertEqual(out["vol_q"].iloc[0], 1)
        self.assertEqual(out["vol_q"].iloc[-1], 5)
        self.assertLess(out["crash_p30"].iloc[0], out["crash_p30"].iloc[-1])
        self.assertTrue((out["size_x"] <= 2.0).all() and (out["size_x"] >= 0.25).all())
        self.assertGreater(out["size_x"].iloc[0], 1)          # calm stock -> larger equal-risk size


class InsiderLedger(unittest.TestCase):
    def test_weekend_needs_no_request(self):
        from datetime import date
        from acrs2.stocks import insider_ledger as L

        class NoNet:
            def get(self, url):
                raise AssertionError("weekend day should not hit the network")
        self.assertEqual(L.fetch_day(NoNet(), date(2026, 12, 5), {}), [])

    def test_missing_daily_index_403_is_not_an_error(self):
        from acrs2.stocks import insider_ledger as L

        class Resp:
            status_code = 403
            text = ""
        sec = L.Sec.__new__(L.Sec)
        sec.gap, sec.last = 0, 0
        sec.s = type("S", (), {"get": lambda self, url, timeout=60: Resp()})()
        self.assertIsNone(sec.get("https://www.sec.gov/Archives/edgar/daily-index/2026/QTR4/form.20261225.idx"))

    def _fake_sec(self, names, files):
        import json as _j
        from acrs2.stocks import insider_ledger as L

        class F:
            def get(self, url):
                if url.endswith("index.json"):
                    return _j.dumps({"directory": {"item": [{"name": n} for n in names]}})
                for k, v in files.items():
                    if url.endswith(k):
                        return v
                return None
        return F()

    def test_company_index_fallback_and_holiday_logic(self):
        from datetime import date
        from acrs2.stocks import insider_ledger as L
        co = ("Company Name   Form Type   CIK   Date Filed   File Name\n" + "-" * 40 + "\n"
              "ACME CORP     4     320193     20261207     edgar/data/320193/0001-26-1.txt\n"
              "ACME CORP     8-K   320193     20261207     edgar/data/320193/0001-26-2.txt\n")
        sec = self._fake_sec(["company.20261207.idx", "company.20261208.idx"], {"company.20261207.idx": co})
        rows = L.day_index(sec, date(2026, 12, 7))
        self.assertEqual([(r["form"], r["cik"]) for r in rows], [("4", 320193)])
        self.assertIsNone(L.day_index(self._fake_sec(["company.20261208.idx"], {}), date(2026, 12, 4)))   # holiday
        with self.assertRaises(L.NotPublishedYet):
            L.day_index(self._fake_sec(["company.20261207.idx"], {}), date(2026, 12, 8))                 # not yet
