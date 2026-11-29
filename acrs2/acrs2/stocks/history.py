"""Long price history (with split events) and point-in-time S&P 500 membership."""
import io
import json
import time
from datetime import date

import pandas as pd
import requests

from ..data import CACHE
from . import universe

PXL = CACHE / "pxl"
WIKI = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"


def fetch_long(ticker, start="2010-01-01"):
    """Daily close/adjclose plus split events, cached per ticker."""
    PXL.mkdir(parents=True, exist_ok=True)
    f = PXL / f"{ticker}.json"
    if f.exists() and time.time() - f.stat().st_mtime < 3 * 86400:
        return json.loads(f.read_text())
    p1 = int(pd.Timestamp(start).timestamp())
    for attempt in range(4):
        try:
            r = requests.get(f"https://query1.finance.yahoo.com/v8/finance/chart/{ticker}",
                             params={"period1": p1, "period2": int(time.time()) + 86400, "interval": "1d",
                                     "events": "div,splits", "includeAdjustedClose": "true"},
                             headers={"User-Agent": "Mozilla/5.0"}, timeout=40)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            res = r.json()["chart"]["result"][0]
            ts = res.get("timestamp") or []
            out = {
                "date": [date.fromtimestamp(t).isoformat() for t in ts],
                "close": res["indicators"]["quote"][0]["close"],
                "adj": (res["indicators"].get("adjclose") or [{"adjclose": None}])[0]["adjclose"],
                "splits": sorted([date.fromtimestamp(v["date"]).isoformat(), v["numerator"] / v["denominator"]]
                                 for v in res.get("events", {}).get("splits", {}).values() if v.get("denominator")),
            }
            f.write_text(json.dumps(out))
            return out
        except Exception:
            time.sleep(2 ** attempt)
    return None


def membership():
    """{ticker: date_added} for today's members. A stock enters the backtest universe only
    from its index entry date, so names added later *because* they did well cannot
    flatter earlier years. Companies that have since left the index are not
    recoverable from this source; `missing_on` counts them."""
    u = universe.load()
    added = pd.to_datetime(u["added"], errors="coerce")
    return {t: (d.date() if pd.notna(d) else date(1957, 3, 4)) for t, d in zip(u["ticker"], added)}


def members_on(added, d):
    return {t for t, a in added.items() if a <= d}


def missing_on(added, d, index_size=500):
    return max(0, index_size - len(members_on(added, d)))
