"""python -m acrs2.stocks [--refresh]  ->  ../ACRS2_Stocks.html"""
import argparse
from pathlib import Path

import numpy as np

from .. import config, data, engine
from . import page, screen

ROOT = Path(__file__).resolve().parents[3]


def rotation_context():
    """Sector ETF status from the ACRS2 rotation model, as of the latest close."""
    frames = data.load(config.ALL_TICKERS, config.START)
    O, C, cash = data.panels(frames)
    res = engine.run(O, C, cash, config.DEFAULT)
    sig = res["strategy"].sig
    d = C.index[-1]
    from ..analyze import is_month_end
    closed = [e for e in res["log"] if is_month_end(e["date"])]
    held = closed[-1]["picks"]
    acwi = C["ACWI"]
    out = {"held": held, "eligible": [], "downtrend": [], "sectors": {}}
    for etf, name in config.SECTORS.items():
        c = C[etf]
        rs3 = None
        if len(c.dropna()) > 64:
            rs3 = float((c.iloc[-1] / c.iloc[-64]) / (acwi.iloc[-1] / acwi.iloc[-64]) - 1)
        if bool(sig["eligible"].at[d, etf]):
            out["eligible"].append(etf)
        if not bool(sig["trend"].at[d, etf]):
            out["downtrend"].append(etf)
        out["sectors"][etf] = {"name": name, "rs3": rs3}
    out["sectors"] = dict(sorted(out["sectors"].items(),
                                 key=lambda kv: -(kv[1]["rs3"] if kv[1]["rs3"] is not None else -9)))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="acrs2.stocks")
    ap.add_argument("--refresh", action="store_true")
    ap.add_argument("--out", default=str(ROOT / "ACRS2_Stocks.html"))
    a = ap.parse_args(argv)
    rot = rotation_context()
    B = screen.build(rotation=rot, refresh=a.refresh)
    Path(a.out).write_text(page.render(B, rot), encoding="utf-8")
    print(f"wrote {a.out}: {B['coverage']}/{B['n']} with fundamentals, as of {B['as_of']}")
    top = [s for s in B["stocks"] if s.get("composite") is not None][:15]
    for s in top:
        pe = s.get("pe")
        print(f"  {s['ticker']:6} {s['sector'][:22]:22} score {s['composite']*100:4.0f}  "
              f"P/E {pe if pe is None else round(pe,1)}  PEGY {s.get('pegy') and round(s['pegy'],2)}  "
              f"F {s.get('fscore')}  {', '.join(f[1] for f in s['flags'][:3])}")


if __name__ == "__main__":
    main()
