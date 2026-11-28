"""SEC EDGAR company facts -> compact, point-in-time fundamentals cache.

Every fact keeps its `filed` date, so any metric can be computed "as known on date X".
SEC asks automated clients to identify themselves: set ACRS2_SEC_UA to "Name contact@domain".
Requests are throttled below SEC's 10/second limit.
"""
import json
import os
import time
from pathlib import Path

import requests

from ..data import CACHE

SEC_DIR = CACHE / "sec"
UA = os.environ.get("ACRS2_SEC_UA", "acrs2-research-script")
URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json"

# metric -> candidate XBRL tags, first match with data wins per period
TAGS = {
    "revenue": ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues",
                "SalesRevenueNet", "RevenueFromContractWithCustomerIncludingAssessedTax",
                "RevenuesNetOfInterestExpense", "InterestAndDividendIncomeOperating"],
    "net_income": ["NetIncomeLoss", "ProfitLoss", "NetIncomeLossAvailableToCommonStockholdersBasic"],
    "eps": ["EarningsPerShareDiluted", "EarningsPerShareBasicAndDiluted", "EarningsPerShareBasic"],
    "op_income": ["OperatingIncomeLoss"],
    "pretax": ["IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest",
               "IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments"],
    "interest_exp": ["InterestExpense", "InterestExpenseNonoperating", "InterestExpenseDebt"],
    "gross_profit": ["GrossProfit"],
    "cogs": ["CostOfRevenue", "CostOfGoodsAndServicesSold", "CostOfGoodsSold"],
    "ocf": ["NetCashProvidedByUsedInOperatingActivities",
            "NetCashProvidedByUsedInOperatingActivitiesContinuingOperations"],
    "capex": ["PaymentsToAcquirePropertyPlantAndEquipment", "PaymentsToAcquireProductiveAssets"],
    "dps": ["CommonStockDividendsPerShareDeclared", "CommonStockDividendsPerShareCashPaid"],
    "dividends_paid": ["PaymentsOfDividendsCommonStock", "PaymentsOfDividends"],
    "buybacks": ["PaymentsForRepurchaseOfCommonStock"],
    "shares_diluted": ["WeightedAverageNumberOfDilutedSharesOutstanding"],
    # instants (balance sheet)
    "shares_out": ["dei:EntityCommonStockSharesOutstanding", "CommonStockSharesOutstanding"],
    "equity": ["StockholdersEquity",
               "StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest"],
    "assets": ["Assets"],
    "cur_assets": ["AssetsCurrent"],
    "cur_liab": ["LiabilitiesCurrent"],
    "cash": ["CashAndCashEquivalentsAtCarryingValue",
             "CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents"],
    "lt_debt": ["LongTermDebtNoncurrent", "LongTermDebt", "LongTermDebtAndCapitalLeaseObligations"],
    "st_debt": ["LongTermDebtCurrent", "DebtCurrent", "ShortTermBorrowings", "CommercialPaper"],
}


def _compact(raw):
    facts = raw.get("facts", {})
    out = {}
    for metric, tags in TAGS.items():
        series = {}
        for tag in tags:
            ns, name = tag.split(":") if ":" in tag else ("us-gaap", tag)
            node = facts.get(ns, {}).get(name)
            if not node:
                continue
            for unit, rows in node["units"].items():
                for r in rows:
                    if r.get("form", "").startswith(("10-K", "10-Q", "20-F", "40-F", "6-K", "8-K")) or ns == "dei":
                        series.setdefault(tag, []).append(
                            [r.get("start"), r["end"], r["val"], r["filed"], r.get("form", "")])
        if series:
            out[metric] = series
    return {"name": raw.get("entityName"), "cik": raw.get("cik"), "facts": out}


def load(cik, refresh=False, max_age_days=3):
    SEC_DIR.mkdir(parents=True, exist_ok=True)
    f = SEC_DIR / f"{int(cik):010d}.json"
    if f.exists() and not refresh and time.time() - f.stat().st_mtime < max_age_days * 86400:
        return json.loads(f.read_text())
    for attempt in range(4):
        try:
            r = requests.get(URL.format(cik=int(cik)), headers={"User-Agent": UA}, timeout=60)
            if r.status_code == 404:
                return None
            r.raise_for_status()
            d = _compact(r.json())
            f.write_text(json.dumps(d, separators=(",", ":")))
            return d
        except Exception:
            time.sleep(2 ** attempt)
    return json.loads(f.read_text()) if f.exists() else None


def load_many(ciks, refresh=False, rate=6.0, progress=True):
    out, last = {}, 0.0
    for i, c in enumerate(ciks):
        f = SEC_DIR / f"{int(c):010d}.json"
        cached = f.exists() and not refresh and time.time() - f.stat().st_mtime < 3 * 86400
        if not cached:
            wait = 1.0 / rate - (time.time() - last)
            if wait > 0:
                time.sleep(wait)
            last = time.time()
        out[c] = load(c, refresh)
        if progress and (i + 1) % 50 == 0:
            print(f"  sec {i+1}/{len(ciks)}", flush=True)
    return out
