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

## Round 1 result: nothing goes forward

Explore years only. Highest t-stats: Quality 0.77, Buyback 0.73, Buyback + insiders 0.30, Momentum 0.18. No hypothesis reached 2.0, so the
confirmation years were not opened.

## Round 2 plan, written before running it: the first days after the filing

The first-5-days gain in BACKTEST.md was found by looking, on companies of $300M to $10B, 2013 to 2026. Not yet seen: 2006 to 2012, larger
companies, and any split of it.

- **Event:** the day the insider rule first becomes true from filings SEC has accepted (then quiet for 90 days). Buy at the next open.
- **Universe:** stocks in the Yahoo file, price $3+, $2M+ traded a day (63-day average). Large = $50M+ a day, small = the rest. Mostly survivors, for both groups.
- **Comparison:** all other universe stocks that day in the same size group and same fifth of past-21-day return, because insiders buy after falls and
  falls bounce on their own.
- **t-stat:** on monthly averages.
- **Costs, round trip:** large 0.10%, small 0.60%.
- **Explore, 2013 to 2019:** holds of 5, 10 and 21 sessions; large and small; six versions: all, 2+ insiders, CEO or CFO, $1M+, after a 10%+ fall in 21 days,
  in an uptrend (above the 50- and 200-day averages, the ACRS condition). 36 in all. Up to three go forward: after-cost mean above 0 and t of 2.0+, highest t first.
- **Confirm, 2006 to 2012 and 2020 to 2026:** after-cost mean above 0 in both periods, pooled after-cost t of 2.13+, and still above 0 after costs when buying at the next
  close instead of the open.

## Round 2 result: three went forward, all three met the written rule, but thinly

"t of 2.0+" in the explore step did not say before or after costs. After costs nothing reached 2.0; before costs exactly three did, and those went forward.

| Rule | Pooled unseen years, after costs, buy at open | t | Buy at next close instead |
|---|---|---|---|
| CEO or CFO bought, small, 10 sessions | +0.98% | 3.04 | +0.16% (t 0.46) |
| $1M+, large, 5 sessions | +0.79% | 3.26 | +0.15% (t 0.55) |
| All, large, 5 sessions | +0.48% | 2.99 | +0.07% (t 0.36) |

## Round 3 plan, written before running it

**A. Account simulation of the CEO/CFO rule (describes it, decides nothing new).** 10 equal slots, buy at the next open if a slot is free, sell at the close of
session 10, idle money earns nothing. 2006 to 2026, costs of 0.3%, 0.6%, 1.0% and 1.5% a round trip, against IWM. Useful only if it beats IWM's return with
no worse a drop at 1.0%, because small stocks at the open can cost more than the 0.6% assumed.

**B. Earnings-call shortages.** Phrases: supply constrained, capacity constrained, sold out, demand exceeding (outpacing, outstripping) supply, on allocation, longer or extended lead
times, unable to meet demand. Buy at the second open after the call, hold 63 sessions, same universe and comparison as round 2 but past return over 63 sessions.

- B1 company: two or more phrases in this call and at least twice its average over the previous four calls.
- B2 industry (Barebone's "three CEOs" idea): three or more companies in an industry used a phrase in the past 60 days, at least 20% of those that reported and at
  least 1.5 times the share a year earlier. Buy each company in that industry on its next call. Yahoo's current industry labels are used.

Large and small separately: 4 tests. Explore 2013 to 2019: after-cost mean above 0 and before-cost t of 2.0+. Confirm 2008 to 2012 and 2020 to 2026: after-cost mean above 0 in both,
pooled after-cost t of 2.13+.

## Attempts to break the CEO/CFO result (after the fact)

| Check | Outcome |
|---|---|
| Same stocks, dates shifted by -120, -60, +40, +80 sessions | nothing positive (-0.63%, -0.46%, +0.24%, -0.03%; t 1.0 or less) |
| Filing dates against a second dataset, since mid-2020 | 97.6% identical, 101,927 rows |
| By year, before costs | positive in 19 of 21 years (not 2018, 2020) |
| By daily volume $2-5M / $5-15M / $15-50M | +1.22% / +1.44% / +1.13%, all t above 3 |
| Without the best 1% of trades | average falls from 1.07% to 0.65% a trade; 53% of trades win |
| When it happens, 2020 to 2026 | +2.29% overnight before the first open (missed), +0.93% that day, +0.60% days 2-5, +0.32% days 6-10, nothing after |

## Round 3 result

**A. Account simulation: not useful by the written rule.** 1,910 trades, 2006 to 2026, price only.

| Round-trip cost | Per year | Worst drop |
|---|---|---|
| 0.3% | +11.8% | -46% |
| 0.6% | +8.8% | -47% |
| 1.0% | +4.9% | -52% |
| 1.5% | +0.2% | -59% |
| IWM | +6.7% | -59% |
| SPY | +8.7% | |

At 1.0% it returns less than IWM. It breaks even with IWM at a cost of roughly 0.8%.

**B. Earnings-call shortages: nothing goes forward.** Explore years, 63 sessions, before costs: company small -0.35% (t -0.26), company large -0.24% (t -0.28),
industry small -1.97% (t -2.74), industry large -0.46% (t -0.71). Confirmation years not opened. This tests companies and industries talking about shortages; it does
not trace a named customer to a named supplier.

## Final answer (56 hypotheses, 3 rounds)

Insider buying does not become a useful quarterly stock-picking signal when combined with momentum, value, quality, buybacks, earnings, fund buying or all of them together.
A CEO or CFO buying at a smaller company does move the price for about 10 sessions, and that is real, but most of it is gone before the next open and
the rest is about the size of trading costs. Nothing here is good enough to add to ACRS. No further splits of this data should be tried: they would be luck.

Scripts: `picks/backtest/r1_*`, `r2*`, `r3*`, run after the steps in BACKTEST.md (also fetch `stock_split_events`, `stock_profile` and
`stock_earning_call_transcripts` from defeatbeta; `iwm.pkl` is IWM's daily close by date).
