#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/path_shape.py
=============================================================================

DESCRIPTION:
Path shape. Two countries can both be up 5% over a window and have got
there very differently: one by beating the pack a little on most days, the
other by one or two big days. A linear momentum or reversal signal cannot
tell them apart, because it only sees the 5%. This script measures HOW the
return arrived, using sign and rank statistics of the daily path, and asks
whether that predicts the next return in the cross-section of countries.

Features over a trailing window of N business days (ending one business
day before the decision date):
  R        cumulative USD log return (plain momentum; -R is reversal)
  U        share of up days minus share of down days ("sign momentum")
  WR       share of days the country beat that day's cross-country median
           return, minus one half ("days won against the pack")
  RR       cumulative return in excess of the daily cross-country median
           ("margin of victory")
  CONSIST  sign(R) * U : how lopsided the day count is in the direction of
           the total move, whichever direction that is (this is minus the
           Da-Gurun-Warachka information-discreteness measure)
  WR_RES   days won that the margin of victory does not explain: residual of
           the cross-sectional rank of WR on the rank of RR
  JUMP     share of the window's absolute movement that came from its two
           largest days (a direct jumpiness measure)

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily, variable 'Tot Return Index' (USD total return)

OUTPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/pathshape_panel_N{N}_{freq}.parquet
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/pathshape_eval_{window}_N{N}_{freq}.json

VERSION: 1.0
LAST UPDATED: 2026-11-17
AUTHOR: Claude (Fable 5.2) for Arjun Divecha

DEPENDENCIES: duckdb, pandas, numpy, scipy (ASADO venv)

USAGE:
  venv/bin/python experiments/2026_11_nonlinear_between_country/path_shape.py --N 20 --freq W
  ... --freq M ; ... --lockbox (refused unless PREREG.md is committed)

NOTES:
- Gross returns; no cost or turnover penalty (house rule).
- One-business-day execution embargo between signal and forward return.
- All 34 T2 buckets. Days on which a market did not trade (zero return on
  a forward-filled level) count as neither up nor down, and neither a win
  nor a loss against the pack.
=============================================================================
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_and_eval import (WAREHOUSE, OUT, DESIGN_END, FIRST_DECISION,  # noqa: E402
                            nw_t, prereg_committed)

FEATURES = ["R", "U", "WR", "RR", "CONSIST", "WR_RES", "JUMP"]


def load_tr() -> pd.DataFrame:
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    d = con.sql("select date, country, value from t2_levels_daily "
                "where variable='Tot Return Index'").df()
    con.close()
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["date"].dt.dayofweek < 5]
    return d.pivot(index="date", columns="country", values="value").sort_index().ffill(limit=5)


def build(N: int, freq: str) -> pd.DataFrame:
    tr = load_tr()
    countries = list(tr.columns)
    lr = np.log(tr).diff()
    lr = lr.where(lr.abs() < 0.35)
    traded = lr.notna() & (lr != 0)
    med = lr.where(traded).median(axis=1)
    rel = lr.sub(med, axis=0).where(traded)
    X, REL, T = lr.to_numpy(), rel.to_numpy(), traded.to_numpy()
    days = tr.index
    pos = {d: i for i, d in enumerate(days)}
    if freq == "M":
        dec = pd.Series(days, index=days).groupby([days.year, days.month]).max().values
        fwd_of = lambda j: dec[j + 1] if j + 1 < len(dec) else None
    else:
        dec = days[days.dayofweek == 2].values
        fwd_of = lambda j: (days[pos[pd.Timestamp(dec[j])] + 5]
                            if pos[pd.Timestamp(dec[j])] + 5 < len(days) else None)
    rows = []
    for j in range(len(dec)):
        D = pd.Timestamp(dec[j]); Dn = fwd_of(j)
        if Dn is None or D < pd.Timestamp(FIRST_DECISION):
            continue
        i1 = pos[D] - 1
        i0 = i1 - N + 1
        if i0 < 1:
            continue
        w, r, t = X[i0:i1 + 1], REL[i0:i1 + 1], T[i0:i1 + 1]
        nt = t.sum(axis=0)
        valid = nt >= int(0.8 * N)
        wz = np.where(t, w, 0.0); rz = np.where(t, np.nan_to_num(r), 0.0)
        R = wz.sum(axis=0)
        U = ((wz > 0).sum(axis=0) - (wz < 0).sum(axis=0)) / np.maximum(nt, 1)
        WR = (rz > 0).sum(axis=0) / np.maximum(nt, 1) - 0.5
        RR = rz.sum(axis=0)
        a = np.sort(np.abs(wz), axis=0)
        JUMP = a[-2:].sum(axis=0) / np.maximum(a.sum(axis=0), 1e-12)
        f = pd.DataFrame({"country": countries, "R": R, "U": U, "WR": WR, "RR": RR,
                          "CONSIST": np.sign(R) * U, "JUMP": JUMP})
        f.loc[~valid, ["R", "U", "WR", "RR", "CONSIST", "JUMP"]] = np.nan
        v = f.dropna(subset=["WR", "RR"])
        f["WR_RES"] = np.nan
        if len(v) >= 20:
            rw, rr = v["WR"].rank().to_numpy(), v["RR"].rank().to_numpy()
            b = np.cov(rw, rr)[0, 1] / np.var(rr, ddof=1)
            f.loc[v.index, "WR_RES"] = (rw - rw.mean()) - b * (rr - rr.mean())
        f["fwd_ret"] = (tr.loc[pd.Timestamp(Dn)] / tr.loc[D] - 1.0).to_numpy()
        f["decision_date"] = D
        rows.append(f)
    return pd.concat(rows, ignore_index=True)


def evaluate(panel: pd.DataFrame, start: str, end: str, lags: int,
             features: list[str] = FEATURES) -> pd.DataFrame:
    p = panel[(panel["decision_date"] >= start) & (panel["decision_date"] <= end)]
    out = []
    for feat in features:
        ics, ls, ns = [], [], []
        for D, g in p.groupby("decision_date"):
            g = g.dropna(subset=[feat, "fwd_ret"])
            if len(g) < 20:
                continue
            ics.append(stats.spearmanr(g[feat], g["fwd_ret"]).statistic)
            q = max(1, len(g) // 5); gs = g.sort_values(feat)
            ls.append(gs["fwd_ret"].iloc[-q:].mean() - gs["fwd_ret"].iloc[:q].mean())
            ns.append(len(g))
        ics, ls = np.array(ics), np.array(ls)
        out.append({"feature": feat, "periods": len(ics), "avg_n": round(float(np.mean(ns)), 1),
                    "mean_ic": round(float(np.nanmean(ics)), 4), "ic_nw_t": round(nw_t(ics, lags), 2),
                    "pct_pos": round(float((ics > 0).mean()), 3),
                    "q5_minus_q1_per_period": round(float(np.nanmean(ls)), 5),
                    "q5q1_nw_t": round(nw_t(ls, lags), 2)})
    return pd.DataFrame(out)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--N", type=int, default=20)
    ap.add_argument("--freq", default="W", choices=["M", "W"])
    ap.add_argument("--lockbox", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    panel = build(a.N, a.freq)
    tag = f"N{a.N}_{a.freq}"
    tmp = OUT / f"pathshape_panel_{tag}.parquet.tmp"
    panel.to_parquet(tmp); tmp.replace(OUT / f"pathshape_panel_{tag}.parquet")
    if a.lockbox:
        if not prereg_committed():
            print("REFUSED: --lockbox needs a committed, unmodified PREREG.md in this directory.")
            return 2
        window, start, end = "lockbox", "2014-12-01", "2100-01-01"
    else:
        window, start, end = "design", FIRST_DECISION, DESIGN_END
    res = evaluate(panel, start, end, lags=3 if a.freq == "M" else 4)
    pd.set_option("display.width", 200)
    print(f"\n=== {window.upper()} | N={a.N}d freq={a.freq} ===")
    print(res.to_string(index=False))
    (OUT / f"pathshape_eval_{window}_{tag}.json").write_text(res.to_json(orient="records", indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
