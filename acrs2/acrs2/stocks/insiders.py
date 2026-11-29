"""Officer/director open-market purchases from SEC's quarterly insider-transactions data sets.

The contact for SEC's User-Agent is read from ACRS2_SEC_UA or .cache/sec_ua.txt (never committed).
Each quarter's zip is reduced to purchase rows and then deleted.
"""
import io
import os
import time
import zipfile

import pandas as pd
import requests

from ..data import CACHE

DIR = CACHE / "form4"
URL = "https://www.sec.gov/files/structureddata/data/insider-transactions-data-sets/{y}q{q}_form345.zip"


def _ua():
    ua = os.environ.get("ACRS2_SEC_UA")
    f = CACHE / "sec_ua.txt"
    if not ua and f.exists():
        ua = f.read_text().strip()
    if not ua:
        raise RuntimeError("Set ACRS2_SEC_UA to 'name email' (SEC requires a contact in the User-Agent).")
    return ua


def _read(z, name, cols):
    return pd.read_csv(io.BytesIO(z.read(name)), sep="\t", usecols=cols, dtype=str, quoting=3, on_bad_lines="skip")


def quarter(y, q):
    DIR.mkdir(parents=True, exist_ok=True)
    out = DIR / f"{y}q{q}_buys.csv"
    if out.exists():
        return pd.read_csv(out, dtype={"issuer_cik": int})
    r = requests.get(URL.format(y=y, q=q), headers={"User-Agent": _ua()}, timeout=300)
    if r.status_code == 404:
        return None
    r.raise_for_status()
    z = zipfile.ZipFile(io.BytesIO(r.content))
    t = _read(z, "NONDERIV_TRANS.tsv", ["ACCESSION_NUMBER", "TRANS_DATE", "TRANS_CODE", "TRANS_SHARES",
                                         "TRANS_PRICEPERSHARE", "TRANS_ACQUIRED_DISP_CD"])
    t = t[(t.TRANS_CODE == "P") & (t.TRANS_ACQUIRED_DISP_CD == "A")]
    s = _read(z, "SUBMISSION.tsv", ["ACCESSION_NUMBER", "FILING_DATE", "DOCUMENT_TYPE", "ISSUERCIK", "ISSUERTRADINGSYMBOL"])
    s = s[s.DOCUMENT_TYPE.isin(["4", "4/A"])]
    o = _read(z, "REPORTINGOWNER.tsv", ["ACCESSION_NUMBER", "RPTOWNERCIK", "RPTOWNER_RELATIONSHIP"])
    rel = o.RPTOWNER_RELATIONSHIP.fillna("")
    o = o[rel.str.contains("Director|Officer", case=False)]
    d = t.merge(s, on="ACCESSION_NUMBER").merge(o, on="ACCESSION_NUMBER")
    d = pd.DataFrame({
        "filed": pd.to_datetime(d.FILING_DATE, format="mixed", errors="coerce"),
        "trans_date": pd.to_datetime(d.TRANS_DATE, format="mixed", errors="coerce"),
        "issuer_cik": pd.to_numeric(d.ISSUERCIK, errors="coerce"),
        "symbol": d.ISSUERTRADINGSYMBOL, "owner": d.RPTOWNERCIK, "relationship": d.RPTOWNER_RELATIONSHIP,
        "value": pd.to_numeric(d.TRANS_SHARES, errors="coerce") * pd.to_numeric(d.TRANS_PRICEPERSHARE, errors="coerce"),
    }).dropna(subset=["filed", "issuer_cik"])
    d["issuer_cik"] = d["issuer_cik"].astype(int)
    d.to_csv(out, index=False)
    return d


def load_all(start=2012, end=None, pause=1.0):
    end = end or pd.Timestamp.today().year
    frames = []
    for y in range(start, end + 1):
        for q in range(1, 5):
            f = DIR / f"{y}q{q}_buys.csv"
            cached = f.exists()
            d = quarter(y, q)
            if d is not None:
                frames.append(d)
                print(f"  {y}q{q}: {len(d)} officer/director purchases", flush=True)
            if not cached:
                time.sleep(pause)
    b = pd.concat(frames, ignore_index=True)
    b["filed"] = pd.to_datetime(b["filed"])
    return b
