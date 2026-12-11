# ACRS2 rotation: rulebook for an independent simulator

Everything needed to re-implement the strategy and check the result against ours.
Rules are frozen from the **2026-11-30** month-end signal (10% volatility cap).
Machine-readable copy: `strategy.json`. Reference outputs: `reference/`.

## 1. Universe (32 ETFs, fixed)

| Group | Tickers |
|---|---|
| Countries (21) | SPY (US), EWC, EWW, EWZ, EWU, EWG, EWQ, EWI, EWP, EWL, EWN, EWD, EWJ, EWA, EWH, EWS, EWY, EWT, FXI, INDA, EZA |
| US sectors (11) | XLK, XLF, XLV, XLY, XLP, XLE, XLI, XLB, XLU, XLRE, XLC |
| Defensive | IEF (7–10y Treasuries) |
| Cash | earns the 13-week T-bill rate (`^IRX`) |

## 2. Data

- **Calendar:** NYSE trading days.
- **Prices:** daily **total-return adjusted** close (dividends reinvested). The open is adjusted by the same factor (`open × adjclose / close`).
- **Cash return per trading day:** `^IRX / 100 / 252`.
- **Minimum history:** an ETF only becomes eligible once it has at least 252 trading days of history. INDA, XLRE and XLC join late because of this.

## 3. Signal: computed at the close of the last trading day of each month

For each ETF, with `C_t` = adjusted close on the signal day:

| Quantity | Formula |
|---|---|
| `vol` | standard deviation of daily log returns over the last **63** sessions × √252 |
| `mom` | average of `C_t / C_(t-L) − 1` for **L = 63, 126, 252** sessions |
| `score` | `mom / vol` |
| Trend gate | `C_t >` average of the last **200** closes |
| Absolute-momentum gate | `C_t / C_(t-252) − 1 >` compounded T-bill return over the same 252 sessions |
| Eligible | both gates true and `score` defined |

## 4. Selection (top 5, with a buffer)

1. Rank the eligible ETFs by `score`, highest first.
2. **Keep** each current holding that is still eligible **and** ranked **8 or better** (top 5 + buffer of 3). If more than 5 qualify, keep the 5 best-ranked.
3. **Fill** the remaining slots with the best-ranked eligible ETFs not already held, up to 5 picks in total.
4. If fewer than 5 ETFs are eligible, the empty slots stay empty.

The buffer depends on what was held last month. To match our trades exactly, start on the same date we do (1999-12-31, holding nothing). Starting later with no holdings may differ for the first few months.

## 5. Sizing

- **Each pick:** `weight = (1/5) × min(1, 0.10 / vol)`. A pick more volatile than 10% a year is scaled down. There is no leverage.
- **Leftover** (`1 − sum of pick weights`, including empty slots):
  - goes to **IEF** if IEF passes the same two gates (above its 200-day average, and a 12-month return above T-bills);
  - otherwise goes to **cash**, earning the T-bill rate.

## 6. Execution and costs

- **Trade at the open of the next trading day** after the signal.
- **Rebalance fully** to the target weights: sell and buy everything needed.
- **Costs:** 10 bps of traded notional (on each buy and each sell), covering commission and slippage.
- **No trading between month-ends.** Weights drift with prices until the next signal.

## 7. Reference outputs, to check your implementation

| File | Contents |
|---|---|
| `reference/signals.csv` | Every signal since 1999-12-31: signal date, execution date, picks, number eligible, exact target weight per ticker, and CASH. **Use only rows with `month_end = True`.** The last row is a mid-month preview. |
| `reference/nav_daily.csv` | Our daily equity curve (start = 1.0) and SPY total return on the same days |
| `reference/holdings_daily.csv` | Our actual daily weights after drift |

Our backtest, 1999-12-31 to 2026-12-11: about 5.6% a year, 8.8% volatility, Sharpe 0.44 vs T-bills, worst drop −14.8%.
If your simulator uses the same data, your monthly target weights should match `signals.csv` to within rounding. Your equity curve should then track `nav_daily.csv` closely.

## 8. Live record so far

| Signal (close) | Executed (open) | Target weights |
|---|---|---|
| 2026-10-30 (12% cap, previous rule) | 2026-11-02 | see `signals.csv` |
| **2026-11-30 (first signal under the frozen 10% rule)** | **2026-12-01** | XLF 11.3%, XLP 11.2%, XLV 10.5%, XLB 10.4%, XLE 8.1%, **cash 48.6%** (IEF below trend) |
| 2026-12-31 | 2027-01-04 | next |

## 9. What to expect when comparing with real trading

| Source of difference | Typical effect |
|---|---|
| Fill price vs the official open | A few bps per trade. Our 10 bps cost assumption covers most of it. |
| Executing later than the next open | Within 3 trading days: no measurable cost. 10 days: return −0.6%/yr and worst drop about −26% (tested). |
| Dividend timing and withholding tax | Small. Foreign ETFs' dividends may be taxed at source. |
| Overriding sizes (more money in favourites) | About +1%/yr return for about twice the drawdown (tested). Not part of the strategy. |
| Rounding to whole shares | Negligible above a few thousand dollars |

## 10. What is not part of the strategy

- The **Stock Lab composite score**: backtested, showed no edge.
- The **insider ledger**: a forward tracking experiment, not a trading rule.
- **Crash-risk sizing** (Stock Lab) is a separate, optional rule for single-stock positions:
  - Size each stock at `median volatility / its volatility` × your normal size, kept between 0.25× and 2×.
  - Volatility = 63-session realised, annualised.
