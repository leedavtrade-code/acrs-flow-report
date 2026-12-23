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
