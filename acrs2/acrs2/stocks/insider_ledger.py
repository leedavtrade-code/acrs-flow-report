"""Forward-only ledger of officer/director open-market purchases in S&P 500 companies.

    python -m acrs2.stocks.insider_ledger            # fetch new filing days, score, write page
    python -m acrs2.stocks.insider_ledger --check D  # parse one past day (YYYY-MM-DD), write nothing

Source: SEC EDGAR daily form index + each Form 4's XML, read the day after filing.
Rows are appended, never rewritten. Each purchase is scored against RSP (equal-weight
S&P 500) from the close of the first trading day after its filing date.
The ledger is evidence for experiments.json trial 11: forward data no one could have fitted.
"""
import argparse
import json
import re
import time
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import requests

from .. import data as D
from . import insiders, screen, universe

PKG = Path(__file__).resolve().parents[2]
ROOT = PKG.parent
LEDGER = PKG / "insider_ledger.csv"
STATE = PKG / "insider_ledger_state.json"
START = date(2026, 11, 30)            # first filing day of the forward record
BENCH = "RSP"
IDX = "https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/{kind}.{d}.idx"
LISTING = "https://www.sec.gov/Archives/edgar/daily-index/{y}/QTR{q}/index.json"
DOC = "https://www.sec.gov/Archives/{path}"
LINE = re.compile(r"^(\S+(?: \S+)?)\s{2,}(.+?)\s{2,}(\d+)\s+(\d{8})\s+(\S+)\s*$")          # form.idx
LINE_CO = re.compile(r"^(.+?)\s{2,}(\S+(?: \S+)?)\s{2,}(\d+)\s+(\d{8})\s+(\S+)\s*$")       # company.idx
COLS = ["filed", "ticker", "company", "owner", "owner_cik", "role", "trans_date", "shares", "price",
        "value", "accession", "recorded_at"]


class Sec:
    def __init__(self, rate=5.0):
        self.s = requests.Session()
        self.s.headers["User-Agent"] = insiders._ua()
        self.gap, self.last = 1.0 / rate, 0.0

    def get(self, url):
        for attempt in range(4):
            wait = self.gap - (time.time() - self.last)
            if wait > 0:
                time.sleep(wait)
            self.last = time.time()
            r = self.s.get(url, timeout=60)
            if r.status_code == 404 or (r.status_code == 403 and "/daily-index/" in url):
                return None                           # SEC answers a missing file with 403; callers decide what that means
            if r.status_code in (429, 503):
                time.sleep(5 * (attempt + 1))
                continue
            r.raise_for_status()
            return r.text
        return None


class NotPublishedYet(Exception):
    """SEC has not posted this day's index and no later day either: try again next run."""


def _listing(sec, d):
    q = (d.month - 1) // 3 + 1
    txt = sec.get(LISTING.format(y=d.year, q=q))
    if txt is None:
        return set()
    return {x["name"] for x in json.loads(txt)["directory"]["item"]}


def day_index(sec, d):
    """Form 4 entries filed on day d, from SEC's daily index.

    SEC posts form.YYYYMMDD.idx and/or company.YYYYMMDD.idx (from 2026-12-07 only the
    company version). The quarter's listing decides: a day with neither file is a market
    holiday only if a later day is already listed; otherwise it is not published yet.
    """
    names = _listing(sec, d)
    tag = d.strftime("%Y%m%d")
    q = (d.month - 1) // 3 + 1
    for kind, rx, form_g, cik_g, path_g in (("form", LINE, 1, 3, 5), ("company", LINE_CO, 2, 3, 5)):
        if f"{kind}.{tag}.idx" in names:
            txt = sec.get(IDX.format(y=d.year, q=q, kind=kind, d=tag))
            if txt is None:
                raise RuntimeError(f"{kind}.{tag}.idx is listed by SEC but could not be read")
            rows = []
            for line in txt.splitlines():
                m = rx.match(line)
                if m and m.group(form_g) in ("4", "4/A"):
                    rows.append({"form": m.group(form_g), "cik": int(m.group(cik_g)), "path": m.group(path_g)})
            return rows
    later = any(n.split(".")[1][:8] > tag for n in names if n.count(".") >= 2 and n.split(".")[1][:8].isdigit())
    if later:
        return None                                   # holiday: SEC posted later days but not this one
    raise NotPublishedYet(tag)


def _t(node, path):
    x = node.find(path)
    return x.text.strip() if x is not None and x.text else None


def parse_form4(text):
    m = re.search(r"<XML>(.*?)</XML>", text, re.S)
    if not m:
        return None, []
    root = ET.fromstring(m.group(1).strip())
    issuer = {"cik": int(_t(root, "issuer/issuerCik") or 0), "symbol": _t(root, "issuer/issuerTradingSymbol")}
    owners = []
    for o in root.findall("reportingOwner"):
        rel = o.find("reportingOwnerRelationship")
        flag = lambda k: (_t(rel, k) or "").lower() in ("1", "true")
        roles = [r for r, k in (("Director", "isDirector"), ("Officer", "isOfficer")) if rel is not None and flag(k)]
        title = _t(rel, "officerTitle") if rel is not None else None
        owners.append({"name": _t(o, "reportingOwnerId/rptOwnerName"), "cik": _t(o, "reportingOwnerId/rptOwnerCik"),
                       "role": "; ".join(roles + ([title] if title else []))})
    owners = [o for o in owners if o["role"] and ("Director" in o["role"] or "Officer" in o["role"])]
    buys = []
    for t in root.findall("nonDerivativeTable/nonDerivativeTransaction"):
        if _t(t, "transactionCoding/transactionCode") != "P":
            continue
        if _t(t, "transactionAmounts/transactionAcquiredDisposedCode/value") != "A":
            continue
        sh = float(_t(t, "transactionAmounts/transactionShares/value") or 0)
        px = float(_t(t, "transactionAmounts/transactionPricePerShare/value") or 0)
        buys.append({"trans_date": _t(t, "transactionDate/value"), "shares": sh, "price": px, "value": sh * px})
    return issuer, [dict(b, owner=o["name"], owner_cik=o["cik"], role=o["role"]) for o in owners for b in buys]


def fetch_day(sec, d, members):
    """All officer/director purchases filed on day d for S&P 500 issuers (None if no index yet)."""
    if d.weekday() >= 5:
        return []                                     # no filings are accepted on weekends
    entries = day_index(sec, d)
    if entries is None:
        return None
    seen, out = set(), []
    for e in entries:
        if e["cik"] not in members:
            continue
        acc = e["path"].rsplit("/", 1)[-1].replace(".txt", "")
        if acc in seen:
            continue
        seen.add(acc)
        txt = sec.get(DOC.format(path=e["path"]))
        if not txt:
            continue
        try:
            issuer, buys = parse_form4(txt)
        except ET.ParseError:
            continue
        if not buys or issuer["cik"] not in members:
            continue
        for b in buys:
            out.append({"filed": d.isoformat(), "ticker": members[issuer["cik"]][0],
                        "company": members[issuer["cik"]][1], "accession": acc, **b})
    return out


def members_map():
    u = universe.load()
    m = {int(c): (t, n) for c, t, n in zip(u.cik, u.ticker, u.name)}
    for tk, old in screen.PREDECESSOR.items():
        m[old] = m[int(u.loc[u.ticker == tk, "cik"].iloc[0])]
    return m


def update(today=None):
    today = today or date.today()
    state = json.loads(STATE.read_text()) if STATE.exists() else {"last_day": (START - timedelta(days=1)).isoformat()}
    led = pd.read_csv(LEDGER, dtype=str) if LEDGER.exists() else pd.DataFrame(columns=COLS)
    sec, members = Sec(), members_map()
    d = date.fromisoformat(state["last_day"]) + timedelta(days=1)
    added = 0
    while d < today:                                  # a day's index is complete only after that day
        try:
            rows = fetch_day(sec, d, members)
        except NotPublishedYet:
            break                                     # index not posted yet: the next run picks it up
        stamp = pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC")
        new = pd.DataFrame([{**r, "recorded_at": stamp} for r in (rows or [])], columns=COLS)
        if len(new):
            have = set(zip(led.accession, led.owner_cik, led.trans_date, led.shares.astype(str)))
            new = new[[k not in have for k in zip(new.accession, new.owner_cik, new.trans_date, new.shares.astype(str))]]
            led = pd.concat([led, new.astype(str)], ignore_index=True)
            added += len(new)
        state["last_day"] = d.isoformat()
        led.to_csv(LEDGER, index=False)               # save after every day, so a later error loses nothing
        STATE.write_text(json.dumps(state, indent=1))
        d += timedelta(days=1)
    led.to_csv(LEDGER, index=False)
    STATE.write_text(json.dumps(state, indent=1))
    return led, added, state["last_day"]


def score(led):
    """1- and 3-month excess return vs RSP from the close of the first trading day after filing."""
    if led.empty:
        return led.assign(ex_1m=np.nan, ex_3m=np.nan), {}
    tick = sorted(set(led.ticker))
    ymap = dict(zip(universe.load().ticker, universe.load().yahoo))
    old = D.CACHE
    D.CACHE = old / "px"
    try:
        frames = D.load([ymap.get(t, t) for t in tick] + [BENCH], "2026-06-01", max_age_hours=12)
    finally:
        D.CACHE = old
    px = pd.DataFrame({k: v["adjclose"] for k, v in frames.items()})
    px = px.loc[D.completed_sessions(px.index)]
    led = led.copy()
    for h, col in ((21, "ex_1m"), (63, "ex_3m")):
        vals = []
        for t, f in zip(led.ticker, led.filed):
            y = ymap.get(t, t)
            i0 = px.index.searchsorted(pd.Timestamp(f), side="right")      # first session after filing day
            if y not in px or i0 + h >= len(px):
                vals.append(np.nan)
                continue
            a, b = px[y].iloc[[i0, i0 + h]], px[BENCH].iloc[[i0, i0 + h]]
            vals.append(a.iloc[1] / a.iloc[0] - b.iloc[1] / b.iloc[0])
        led[col] = vals
    # one observation per company per filing day (several insiders/lots share one outcome)
    ev = led.drop_duplicates(["ticker", "filed"])
    summ = {}
    for col in ("ex_1m", "ex_3m"):
        x = ev[col].dropna().astype(float)
        summ[col] = {"n": int(len(x)), "mean": float(x.mean()) if len(x) else None,
                     "median": float(x.median()) if len(x) else None,
                     "hit": float((x > 0).mean()) if len(x) else None,
                     "t": float(x.mean() / x.std(ddof=1) * np.sqrt(len(x))) if len(x) > 2 and x.std() > 0 else None}
    return led, summ


def main(argv=None):
    ap = argparse.ArgumentParser(prog="acrs2.stocks.insider_ledger")
    ap.add_argument("--check", help="parse one past filing day and print, without writing")
    a = ap.parse_args(argv)
    if a.check:
        rows = fetch_day(Sec(), date.fromisoformat(a.check), members_map())
        print(json.dumps(rows, indent=1) if rows is not None else "no index for that day")
        return
    led, added, last = update()
    scored, summ = score(led)
    from .insider_page import render
    (ROOT / "ACRS2_Insiders.html").write_text(render(scored, summ, last, START), encoding="utf-8")
    print(f"ledger: {len(led)} rows (+{added}), processed through {last}; summary {json.dumps(summ)}")


if __name__ == "__main__":
    main()
