# ACRS2

A rebuild of the ACRS flow report from first principles. The v1 code was not reused.

```
cd acrs2
python -m acrs2              # downloads Yahoo EOD data (cached 12h) -> ../ACRS2_Report.html + .json
python -m acrs2 --no-grid    # skip the 54-variant robustness grid (~2s instead of ~30s)
python -m pytest tests       # 12 tests, synthetic data, no network
```

Needs `numpy`, `pandas`, `requests`.

## What it is

A monthly relative-strength rotation across **21 country ETFs and 11 US sector ETFs**:

1. Score = average 3/6/12-month total return ÷ 3-month volatility.
2. Eligible only if price > 200-day average **and** the 12-month return beats T-bills.
3. Hold the top 5 eligible names. A holding stays while it ranks in the top 8.
4. Each slot gets 1/5 of capital, scaled down if the ETF's volatility is above 10%. No leverage.
   (12% until 2026-11-29; changed to 10% after trial 13, which chose the cap by its stressed bad-case outcome.)
5. Leftover capital goes to IEF if its trend is up, otherwise T-bills.
6. Signal at the month-end close, fill at the next open, 10 bps per side.

## Why it's built this way (vs v1)

| v1 problem | ACRS2 |
|---|---|
| Single-stock backtest on today's S&P 500: survivorship bias of ~8 pts/yr. The corrected run had no edge over SPY | A fixed ETF universe. ETFs don't get dropped from an index for doing badly |
| Many interacting rules (setups A/B/C, triggers, cancels, shadow books, discretion) | 7 parameters, all printed on the report |
| Tuned on the same data it was scored on | Default fixed before any download (`experiments.json` #1); all 54 grid variants counted in the deflated Sharpe |
| Compared only to SPY | Also SPY scaled to the same volatility, and an equal-weight universe (the "no-skill" baseline) |
| Stop and gap exits leaked ~30R | No stops. Risk comes from the trend gates and volatility-capped sizing |
| Builder not in the repo | One command rebuilds everything from raw data |

## Results (10% cap, as of 2026-11-27, Dec 1999 onward)

| | CAGR | Vol | Sharpe | Max DD |
|---|---|---|---|---|
| ACRS2 (10% cap) | 5.6% | 8.8% | 0.44 | −15% |
| ACRS2 (12% cap, previous) | 6.1% | 10.2% | 0.44 | −16% |
| SPY | 7.9% | 19.3% | 0.39 | −55% |
| SPY at the same vol as the 10% cap | 5.0% | 8.6% | 0.38 | −29% |
| Equal-weight universe | 7.4% | 20.0% | 0.36 | −59% |

**Choosing the cap (trial 13):** 5,000 simulated 10-year futures plus a surprise −15% overnight shock per decade.
At 10%, the bad case (5th percentile) is +0.7%/yr, the middle 4.9%/yr, the good case 9.2%/yr, and the chance of a 30%+ drop is 3.7%
(12%: +0.5 / 5.4 / 10.3%, 8.7%; 15%: +0.1 / 5.8 / 11.6%, 18%).

**Honest read:** it doesn't beat SPY on return. It's a lower-risk way to hold equities,
with about half the drawdown of SPY at the same volatility. The return edge at the same
volatility (+0.7%/yr) isn't statistically significant. The deflated Sharpe is 0.947,
just under the 0.95 bar. The default sits mid-pack in the grid (Sharpe 0.35–0.53).

## Stock Lab (stock picking)

```
python -m acrs2.stocks       # -> ../ACRS2_Stocks.html (first run ~10 min: 503 SEC filings + prices + splits)
```

The rotation board shows where money is flowing. The Stock Lab picks stocks inside that.

- **Universe:** today's S&P 500. **Fundamentals:** SEC EDGAR company facts, used only once
  *filed*, so restatements never leak backward. **Prices:** Yahoo end-of-day.
- **Per stock:** P/E, PEG, PEGY, EV/EBIT, P/S, P/B, FCF yield, dividend yield, shareholder yield,
  EPS and revenue growth (1y/3y), ROE, margins, debt/equity, interest cover, accruals, dilution,
  Piotroski F-score, 12-1 month momentum, strength vs its sector ETF, 200-day, 52-week high.
- **Four pillars** (Value, Quality, Growth, Momentum), each a percentile *within the stock's sector*.
  Composite = their average.
- **Flags:** PEGY < 1, value-trap risk, loss-making, diluting, high leverage, weak cash conversion,
  derived EPS, SEC data lag, and the sector's status on the rotation board.
- **Screens:** growth at a fair price, quality compounders, deep value (not a trap),
  momentum + sector tailwind, dividend income.

Data handling that matters:
- Per-share numbers filed before a stock split are restated to the post-split basis.
- Quarters are derived from year-to-date figures when a filer doesn't report each quarter
  separately (Q2 = H1 − Q1, and so on). This includes 16-week retail first quarters.
- When there's no EPS tag, EPS is derived as net income ÷ weighted diluted shares, and flagged.
  Multi-class firms without that share count (Visa, Berkshire) show n/a rather than a wrong number.
- Successor registrants are merged with their predecessor (`screen.PREDECESSOR`, e.g. XOM).
- Growth used in PEG/PEGY is capped at 50%/yr. The raw growth rate is still shown.
- SEC's structured-data API lags some filers (mostly utilities, plus C, FDX). Those stocks are
  flagged "SEC data ends …".

**Not yet done:** the composite score is a ranking, not a tested return forecast. Next steps:
a point-in-time backtest using historical index membership, and forward estimates, which need
a paid data feed.

## Forward record

The rules were frozen on 2026-11-27 and re-frozen on 2026-11-30 after the cap change (`config.FREEZE`). Each month-end signal after that is
appended to `forward_ledger.json`. Commit it each month. Recorded rows are never rewritten.
If the current code would produce a different signal for a recorded date, the report flags it.

## Rules for changing it

- Add a row to `experiments.json` **before** running a test. Never delete rows.
- Don't adopt a variant because it won in the grid. `k=7` did, and it's logged as a candidate
  that needs 24 months of forward record first.
