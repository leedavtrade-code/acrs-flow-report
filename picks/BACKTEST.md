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
