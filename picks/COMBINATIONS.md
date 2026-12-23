# Can insider buying work in combination? Plan, written before any combination was run (2026-12-23)

Same data, universe, returns and comparison method as [BACKTEST.md](BACKTEST.md). The insider rule alone has already been seen on
all years; no partner signal or combination has been seen on any year.

**Split.** Explore on quarters 2013-06-30 to 2019-12-31. Confirm once on 2020-03-31 to 2026-03-31.

**Partner signals**, each using only what was public at the quarter end. "Good" = best third of the universe that quarter.

| Signal | Definition |
|---|---|
| Momentum | price change over the past four quarters |
| Value | average rank of net income / market cap and operating cash flow / market cap |
| Quality | average rank of net income / assets and operating cash flow / assets |
| Buyback | (shares repurchased - shares issued, in dollars) / market cap, latest annual report |
| Earnings improving | latest quarter's net income minus the same quarter a year earlier, / market cap |
| Funds arriving | growth in the number of 13F holders in the latest quarter public at the time (one quarter old) |
| All-round | average rank of the six |

**Hypotheses, 16 in all.** 7 partners alone. 7 partners each with the insider rule. Plus two better insider rules: without routine buyers (people who
bought in the same calendar month in each of the past three years), and heavy buying (bought / market cap in the top half of insider stocks).

**Measure.** Average return minus the rest of the universe in the same size third (all stocks not in the group), one value per quarter.

**Explore.** Up to three hypotheses go forward: highest t-stat, t of 2.0 or more.
**Confirm.** t of 2.13 or more on the unseen years (one-sided 5% shared over three tries), positive after costs of 0.6% times actual turnover,
and for a combination it must also beat its partner alone, otherwise the insider part adds nothing.
**If nothing goes forward or nothing confirms, the answer is no.** The confirmation years are then used up for these signals.
