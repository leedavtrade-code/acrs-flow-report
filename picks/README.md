# Pick cards, insider buying and paper books

```
python picks/pick_cards.py                    # after each daily refresh, ~15 s
python -m unittest picks/test_pick_cards.py
```

Needs numpy and requests. Reads the board inside `index.html`, writes `ACRS_Pick_Cards.html`,
`picks/pick_cards.json` and `picks/signal_ledger.json`. It changes nothing in the live model.

**Labels** (frozen as `pc-v1.0`)

| Label | When |
|---|---|
| Avoid | last close below the 50-day average, or earnings within 14 days (ACRS's own entry block) |
| Caution | volatility in the top fifth of the S&P 500, or correlation 0.80+ with a paper holding, or board data that doesn't match the market |
| Clear | none of those. Not a forecast that the stock rises |

**Paper books.** Two $10,000 books start with triggers dated 2026-12-23. One buys every trigger ACRS
allows (its earnings block applies to both), the other only Clear ones, with the same engine: next open, 1% risk on a 2.5 ATR stop, 25% cap,
6 slots, 2 per sector, sell the open after a close below the 50-day average, 10 bps a side.
Registered as `pick-card-clear-filter` in `ml/experiments.json`, with the pass rule.

**Signal ledger** is append-only. Commit it after each run. Missed days are recovered from the git history of
`index.html`; such rows are marked `late`. Changing a rule means a new experiment id and a new `START`.

**Insider buying** is context only: it failed ACRS2 trial 11. Source is Yahoo's Form 4 feed, which misses some
filings; ACRS2's SEC ledger fills the gaps for the days it covers. Dates are trade dates, not filing dates.
Holder changes come from quarterly 13F filings and are up to 45 days old when published.

# Hidden gems

```
python picks/gems.py                          # weekly, about a minute
python -m unittest picks/test_gems.py
```

Our own model (`hg-v1.0`) for leads outside the S&P 500. Writes `ACRS_Hidden_Gems.html`, `picks/gems.json`
and the append-only `picks/gems_record.json`. Nothing feeds the ACRS shortlist.

| Part | From |
|---|---|
| Open-market insider buys only; stronger when several buy together, in size, after a drop | logic Barebone AI describes publicly |
| 6 analysts or fewer, extra point for 3 or fewer | ours: that is what makes a stock overlooked |
| Profit, cash flow, growth, debt, 50-day trend, liquidity | ours |
| Not included: earnings-call shortages, new fund positions, Congress, social debate | Barebone uses them; no reliable free feed is wired in |

**Registered 2026-12-22, before any outcome was known.** A backtest of the insider rule, run the day after, **failed**: see [BACKTEST.md](BACKTEST.md). Hypothesis: the top 10 beat IWM over the
next 63 sessions. Every stock that passes the gates is recorded, gem or not, at most once per 126 sessions.
Judged once, on or after 2027-12-23. Pass: 40+ gems with a 63-session result, mean excess t-stat 2.5+, positive median,
and gems ahead of the stocks that only passed. This is a separate sleeve, so it does not count towards the
ACRS trial total in `ml/experiments.json`. ACRS2 trial 11 (insider buying) failed on S&P 500 stocks; this universe was not tested.
Changing a gate, check or `TOP_N` means a new version and a new record.
