"""Evaluate experiments.json trial 11 (insider buying) exactly as registered."""
import numpy as np
import pandas as pd

from . import backtest as B, confluence as CF, insiders, research as RS, screen


def flags(buys, u, months, window=90):
    cik2t = dict(zip(u.cik.astype(int), u.ticker))
    for tk, old in screen.PREDECESSOR.items():
        cik2t[old] = tk
    b = buys[buys.issuer_cik.isin(cik2t)].copy()
    b["ticker"] = b.issuer_cik.map(cik2t)
    out = {}
    for t in months:
        w = b[(b.filed > t - pd.Timedelta(days=window)) & (b.filed <= t)]
        g = w.groupby("ticker").agg(n_insiders=("owner", "nunique"), value=("value", "sum"))
        out[t] = g
    return out


def run():
    scores, months, A, u = RS.load()
    buys = insiders.load_all(2012)
    last = buys["filed"].max()
    months = [t for t in months if t <= last]          # beyond the data, "no buying" would be false
    scores = {t: v for t, v in scores.items() if t <= last}
    F = flags(buys, u, months)
    reg = CF.market_regime(months)
    res = {}
    for h in (1, 3, 6, 12):
        fwd = B.forward_returns(A, months, u, h)
        rows = []
        for t, df in scores.items():
            if t not in fwd:
                continue
            uni = df["ticker"].to_frame()
            uni["ret"] = uni["ticker"].map(fwd[t])
            uni = uni.dropna()
            if len(uni) < 50:
                continue
            uni["ex"] = uni["ret"] - uni["ret"].mean()
            g = F[t]
            for name, sel in (("any_buy", g.index), ("cluster", g[g.n_insiders >= 2].index)):
                x = uni[uni.ticker.isin(sel)]
                if len(x):
                    rows.append({"date": t, "flag": name, "ex": x.ex.mean(), "hit": (x.ex > 0).mean(),
                                 "n": len(x), "regime": reg[t]})
        R = pd.DataFrame(rows)
        for name, g in R.groupby("flag"):
            g = g.set_index("date").sort_index()
            step = g["ex"].iloc[::h]
            yr = g["ex"].groupby(g.index.year).mean()
            rg = g.groupby("regime")["ex"].agg(["mean", "size"])
            res[(name, h)] = {
                "months": len(g), "avg_names": g["n"].mean(),
                "excess_ann": g["ex"].mean() * 12 / h, "t_nonoverlap": B.tstat(step), "hit": g["hit"].mean(),
                "years_positive": f"{int((yr > 0).sum())}/{len(yr)}",
                "uptrend_ann": rg.loc["uptrend", "mean"] * 12 / h if "uptrend" in rg.index else np.nan,
                "downtrend_ann": rg.loc["downtrend", "mean"] * 12 / h if "downtrend" in rg.index else np.nan,
                "downtrend_months": int(rg.loc["downtrend", "size"]) if "downtrend" in rg.index else 0,
                "by_year": {int(k): round(v * 1200 / h, 1) for k, v in yr.items()},
            }
    return res


if __name__ == "__main__":
    for (name, h), v in sorted(run().items()):
        by = v.pop("by_year")
        print(f"{name:8} {h:>2}m  " + "  ".join(f"{k}={round(x,3) if isinstance(x,float) else x}" for k, x in v.items()))
        if h == 6:
            print("          by year (%/yr):", by)
