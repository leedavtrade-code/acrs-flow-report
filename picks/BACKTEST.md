# Hidden gems backtest: insider rules, 2013 to 2026

## Plan, written before any return was calculated (2026-12-23)

**Question.** Do small and mid caps that pass the insider rule in `gems.py` beat similar stocks that do not?

**Why quarterly.** Free price histories leave out nearly every company delisted before 2025, which flatters a backtest.
Fund 13F filings report value and shares for every holding each quarter, dead companies included, so value / shares gives
a quarter-end price for all of them. The next quarter is also the 63-session horizon `hg-v1.0` is judged on.

**At each quarter end** from 2013-06-30, using only filings SEC had accepted by the close that day:

- Universe: price $3+, market cap $300M to $10B, latest annual report with positive revenue, net income and operating cash flow.
- Insider group: universe stocks meeting the live rule over 90 days. Officers and directors as people, not 10% owners or companies;
  open-market purchases; bought more than sold; two people with $25K+ each or one with $250K+.
- Comparison group: the other universe stocks in the same size third.
- Return: price change to the next quarter end, split-adjusted, no dividends on either side.
- A stock with no next price gets 0% in the base case and -30% in the stress case.

**Main number.** Each quarter's average insider-group return minus the comparison group, one value per quarter; t-stat over quarters.

**Pass, all required.** t-stat 2.5+; still positive after 0.6% round-trip trading cost; positive in both 2013-2019 and
2020-2026; still positive in the stress case.

**Also reported, cannot change the verdict.** Two and four quarters; several insiders within 30 days; $1M+; CEO or CFO; under $2B;
few fund holders (a stand-in for few analysts); comparison also matched on past-quarter return; excess over IWM;
1-month daily result on stocks that still exist (that one is survivor-biased).

**Cannot be tested.** Past analyst counts and Yahoo's score inputs are not available, so this tests the insider rule, not the 0 to 9 score.
Daily volume is not available for dead companies, so the $2M-a-day gate is not applied.

## Result, 2026-12-23: FAILED

3,443 stock-quarters passed the insider rule, across 52 quarters (2013-06-30 to 2026-03-31).

| Test | Result per quarter vs similar stocks | t-stat | Needed |
|---|---|---|---|
| **Main** | **-0.15%** (95% range about -0.9% to +0.6%) | **-0.40** | 2.5+ : fail |
| After 0.6% trading cost | -0.75% | | above 0 : fail |
| 2013-2019 / 2020-2026 | -0.52% / +0.25% | -0.99 / 0.48 | both above 0 : fail |
| Stress case (-30% if gone) | +0.14% | 0.38 | above 0 : pass |

| Also reported | Result | t-stat |
|---|---|---|
| Held two quarters / four quarters | -0.74% / -0.61% | -1.22 / -0.62 |
| Several insiders within 30 days | -0.60% | -1.25 |
| $1M+ bought | -0.04% | -0.05 |
| CEO or CFO | -0.78% | -1.34 |
| Under $2B | -0.05% | -0.11 |
| Few fund holders | -0.34% | -0.71 |
| Also matched on past-quarter return | -0.13% | -0.40 |
| Minus IWM (price only) | -0.38% | -0.75 |
| Daily, 1 month after the filing (survivors only) | -0.06% | -0.24 |

**Looked at afterwards, not in the plan, so hints at most.** Daily, first 5 sessions: +0.44%, t 3.84, before costs and on
survivors only; a 0.6% round trip is larger than that. Daily, 63 sessions: +0.16%, t 0.33.
Bought after a 20% fall in the quarter: -1.31%, t -1.01, 736 cases.

**Checks.** 98.5% of 180,259 quarterly returns match Yahoo within 1 point, average gap 0.02 points. Same test on Yahoo prices: -0.42%,
t -1.27. 99.8% of signals since mid-2020 also appear in a second Form 4 dataset; signals rebuilt from it: +0.47%, t 0.88 (mine on the
same quarters: +0.24%, t 0.44). Random picks give |t| above 2 in 7% of 60 tries.

**Limits.** Tests the insider rule, not the 0 to 9 score. Past analyst counts and daily volume were not available; S&P 500 members under
$10B were not removed. Buys can be up to 90 days old at the quarter end. The range does not rule out a small edge (under about 0.6% a quarter).

**Run again.** From an empty folder, with duckdb, pandas, pyarrow and requests installed: fetch the files below with
`1_fetch.py REPO PATTERN FOLDER`, then run `picks/backtest/2_` to `8_` in order. Hugging Face revisions used:

| Repo | Pattern | Folder | Revision |
|---|---|---|---|
| ZipLime/institutional-portfolio-13f | `^data/holdings/` | hf/f13 | 8f562235 |
| ZipLime/insider-trading | `^data/pit/` | hf/zi | 5748bebc |
| ZipLime/company-fundamentals | `^data/fundamentals_wide/` | hf/fu | 33eee0de |
| ZipLime/security-master | `parquet$` | hf/sm | 3b922e65 |
| defeatbeta/yahoo-finance-data | `^data/US/stock_prices` | hf/db | 71ffacf7 |
| XOOMAR/sec-form-4-insider-transactions | the csv, saved as `dl/xoo.csv` | | 2026-12-23 |
