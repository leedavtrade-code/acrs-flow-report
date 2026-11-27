"""End-of-day data from Yahoo's chart endpoint, cached as CSV.

Returns total-return-adjusted open and close panels aligned on the SPY calendar.
"""
import os
import time
from pathlib import Path

import numpy as np
import pandas as pd
import requests

CACHE = Path(os.environ.get("ACRS2_CACHE", Path(__file__).resolve().parents[1] / ".cache"))
URL = "https://query1.finance.yahoo.com/v8/finance/chart/{t}"


def _fetch(ticker, start):
    p1 = int(pd.Timestamp(start).timestamp())
    p2 = int(time.time()) + 86400
    params = {"period1": p1, "period2": p2, "interval": "1d", "events": "div,splits",
              "includeAdjustedClose": "true"}
    last = None
    for attempt in range(4):
        try:
            r = requests.get(URL.format(t=ticker), params=params, timeout=30,
                             headers={"User-Agent": "Mozilla/5.0"})
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            q = res["indicators"]["quote"][0]
            idx = pd.to_datetime(res["timestamp"], unit="s").normalize()
            df = pd.DataFrame({"open": q["open"], "close": q["close"]}, index=idx)
            adj = res["indicators"].get("adjclose")
            df["adjclose"] = adj[0]["adjclose"] if adj else df["close"]
            df = df[~df.index.duplicated(keep="last")].dropna(subset=["close"])
            return df
        except Exception as e:  # network hiccup: back off and retry
            last = e
            time.sleep(2 ** attempt)
    raise RuntimeError(f"download failed for {ticker}: {last}")


def load(tickers, start, refresh=False, max_age_hours=12):
    CACHE.mkdir(parents=True, exist_ok=True)
    frames = {}
    for t in tickers:
        f = CACHE / f"{t.replace('^', '_')}.csv"
        fresh = f.exists() and (time.time() - f.stat().st_mtime) < max_age_hours * 3600
        if f.exists() and fresh and not refresh:
            df = pd.read_csv(f, index_col=0, parse_dates=True)
        else:
            df = _fetch(t, start)
            df.to_csv(f)
        frames[t] = df
    return frames


def completed_sessions(index, now=None):
    """Drop today's bar while the US session may still be open (before 16:15 New York).

    A signal computed on a half-finished bar is a different signal from the one
    the backtest used, so it is never shown.
    """
    now = now or pd.Timestamp.now(tz="America/New_York")
    today = pd.Timestamp(now.date())
    if len(index) and index[-1] == today and (now.hour, now.minute) < (16, 15):
        return index[:-1]
    return index


def panels(frames, calendar="SPY"):
    """Adjusted open/close panels on the calendar ticker's trading days.

    Adjusted open = open * adjclose / close, so open->close and close->open
    returns include dividends consistently.
    """
    cal = completed_sessions(frames[calendar].index)
    close, open_ = {}, {}
    for t, df in frames.items():
        if t.startswith("^"):
            continue
        df = df.reindex(cal)
        factor = df["adjclose"] / df["close"]
        c = df["adjclose"]
        o = (df["open"] * factor).where(df["open"] > 0)
        o = o.fillna(c.shift(1))          # missing open: assume flat from prior close
        close[t], open_[t] = c, o
    C = pd.DataFrame(close).ffill(limit=5)
    O = pd.DataFrame(open_)
    O = O.where(C.notna())
    # daily cash yield from the 13-week bill (percent, annual) -> per-day return
    irx = frames.get("^IRX")
    if irx is not None:
        y = irx["close"].reindex(cal).ffill().fillna(0.0)
        cash = (y / 100.0 / 252.0).clip(lower=0)
    else:
        cash = pd.Series(0.0, index=cal)
    return O, C, cash.rename("cash")
