"""S&P 500 constituents (current list) with GICS sector -> sector ETF map."""
import io
import time

import pandas as pd
import requests

from ..data import CACHE

URL = "https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv"
SECTOR_ETF = {
    "Information Technology": "XLK", "Financials": "XLF", "Health Care": "XLV",
    "Consumer Discretionary": "XLY", "Consumer Staples": "XLP", "Energy": "XLE",
    "Industrials": "XLI", "Materials": "XLB", "Utilities": "XLU", "Real Estate": "XLRE",
    "Communication Services": "XLC",
}


def load(refresh=False):
    f = CACHE / "sp500.csv"
    CACHE.mkdir(parents=True, exist_ok=True)
    if refresh or not f.exists() or time.time() - f.stat().st_mtime > 7 * 86400:
        r = requests.get(URL, timeout=30)
        r.raise_for_status()
        f.write_text(r.text)
    df = pd.read_csv(f)
    df = df.rename(columns={"Symbol": "ticker", "Security": "name", "GICS Sector": "sector",
                            "GICS Sub-Industry": "industry", "Date added": "added", "CIK": "cik"})
    df["yahoo"] = df["ticker"].str.replace(".", "-", regex=False)
    df["sector_etf"] = df["sector"].map(SECTOR_ETF)
    return df[["ticker", "yahoo", "name", "sector", "industry", "added", "cik", "sector_etf"]]
