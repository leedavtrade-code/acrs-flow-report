"""Universe and pre-registered parameters.

The DEFAULT parameters below were written down before the first backtest was run
(see experiments.json, trial #1). They are not to be changed after looking at a
result. Any alternative goes into experiments.json first and is reported as a
trial, so the deflated Sharpe ratio counts it.

Change log:
  2026-11-29  target_vol 0.12 -> 0.10, the owner's choice of risk level after trial 13
              (cap chosen by its stressed bad-case outcome). FREEZE reset to 2026-11-30.
"""
from dataclasses import dataclass, field, replace
from itertools import product

# --- Universe -----------------------------------------------------------------
# US-listed ETFs only. They trade on the same exchange calendar (no time-zone
# mismatch between "Japan" and "US" closes), and an ETF universe has no
# survivorship bias of the kind that sank the single-stock version: the list is
# fixed in advance and nothing is added because it did well.
COUNTRIES = {
    "SPY": "United States", "EWC": "Canada", "EWW": "Mexico", "EWZ": "Brazil",
    "EWU": "United Kingdom", "EWG": "Germany", "EWQ": "France", "EWI": "Italy",
    "EWP": "Spain", "EWL": "Switzerland", "EWN": "Netherlands", "EWD": "Sweden",
    "EWJ": "Japan", "EWA": "Australia", "EWH": "Hong Kong", "EWS": "Singapore",
    "EWY": "South Korea", "EWT": "Taiwan", "FXI": "China", "INDA": "India",
    "EZA": "South Africa",
}
SECTORS = {
    "XLK": "Technology", "XLF": "Financials", "XLV": "Health Care",
    "XLY": "Consumer Discretionary", "XLP": "Consumer Staples", "XLE": "Energy",
    "XLI": "Industrials", "XLB": "Materials", "XLU": "Utilities",
    "XLRE": "Real Estate", "XLC": "Communication Services",
}
DEFENSIVE = "IEF"          # 7-10y Treasuries; used only while its own trend is up
CASH_RATE = "^IRX"         # 13-week T-bill yield, accrued daily on cash
BENCHMARKS = {"SPY": "S&P 500", "ACWI": "MSCI ACWI"}

UNIVERSE = {**COUNTRIES, **SECTORS}
ALL_TICKERS = sorted(set(UNIVERSE) | {DEFENSIVE, CASH_RATE} | set(BENCHMARKS))

START = "1998-12-01"

# Rules frozen on this date. Everything after it is the out-of-sample record; every
# month-end signal from here on is appended to forward_ledger.json and committed.
FREEZE = "2026-11-30"


@dataclass(frozen=True)
class Params:
    lookbacks: tuple = (63, 126, 252)   # 3, 6, 12 months of trading days
    vol_window: int = 63                # realised-vol window for risk adjustment
    sma: int = 200                      # trend filter
    top_k: int = 5                      # slots
    buffer: int = 3                     # a holding is kept while ranked <= top_k + buffer
    target_vol: float = 0.10            # per-slot volatility cap (annualised); was 0.12 until 2026-11-29
    rebalance: str = "M"                # month-end signal, next-open execution
    cost_bps: float = 10.0              # per unit of turnover (one side), incl. slippage

    def label(self):
        lb = "/".join(str(x // 21) for x in self.lookbacks)
        return f"lb{lb} sma{self.sma} k{self.top_k} vol{int(self.target_vol*100)}"


DEFAULT = Params()


def robustness_grid():
    """Every variant counted as a trial. Reported as a distribution, never 'pick the best'."""
    out = []
    for lb, sma, k, tv in product(
        [(126, 252), (63, 126, 252), (21, 63, 126, 252)],
        [150, 200],
        [3, 5, 7],
        [0.10, 0.12, 0.15],
    ):
        out.append(replace(DEFAULT, lookbacks=lb, sma=sma, top_k=k, target_vol=tv))
    return out
