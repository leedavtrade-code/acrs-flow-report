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
4. Each slot gets 1/5 of capital, scaled down if the ETF's volatility is above 12%. No leverage.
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

## Results (as of 2026-11-25, Dec 1999 onward)

| | CAGR | Vol | Sharpe | Max DD |
|---|---|---|---|---|
| ACRS2 | 6.1% | 10.2% | 0.44 | −16% |
| SPY | 7.9% | 19.3% | 0.39 | −55% |
| SPY at same vol | 5.4% | 10.0% | 0.38 | −33% |
| Equal-weight universe | 7.4% | 20.0% | 0.36 | −59% |

**Honest read:** it doesn't beat SPY on return. It's a lower-risk way to hold equities,
with about half the drawdown of SPY at the same volatility. The return edge at the same
volatility (+0.7%/yr) isn't statistically significant. The deflated Sharpe is 0.947,
just under the 0.95 bar. The default sits mid-pack in the grid (Sharpe 0.35–0.53).

## Forward record

The rules were frozen on 2026-11-27 (`config.FREEZE`). Each month-end signal after that is
appended to `forward_ledger.json`. Commit it each month. Recorded rows are never rewritten.
If the current code would produce a different signal for a recorded date, the report flags it.

## Rules for changing it

- Add a row to `experiments.json` **before** running a test. Never delete rows.
- Don't adopt a variant because it won in the grid. `k=7` did, and it's logged as a candidate
  that needs 24 months of forward record first.
