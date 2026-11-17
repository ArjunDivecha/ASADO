#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/build_and_eval.py
=============================================================================

DESCRIPTION:
Shock-type momentum. Plain country momentum adds up every past return the
same way. This script instead splits each country's trailing equity return
by WHAT KIND of week produced it, read off the joint SIGN of three of the
country's own markets in that week: its stock market (in local currency),
its currency against the dollar, and its 10-year government bond yield.

  * stocks and currency move the same way      -> "confirmed" (country /
    capital-flow news: foreigners are buying or selling the whole country)
  * stocks and currency move opposite ways     -> "unconfirmed" (the stock
    move is offset by the currency: monetary or translation news)
  * stocks and yields move the same way        -> "growth" news
  * stocks and yields move opposite ways       -> "discount-rate" news,
    split by the currency into "risk premium" (currency moves with stocks)
    and "monetary" (currency moves against stocks)

The sign conditioning is the nonlinearity: none of these features can be
written as a linear function of the three return series, and none exists in
the T2 factor set, which transforms each series on its own.

It builds a month-end panel of these features and measures, for each one,
the cross-sectional rank correlation with next-month USD country return.
The DESIGN window is open for exploration. The LOCKBOX window is refused
unless --lockbox is passed, and --lockbox is refused unless PREREG.md in
this directory is committed to git.

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily (read-only): 'Tot Return Index' (USD total-return
    country index), 'Currency' (spot vs USD), '10Yr Bond' (yield, %).
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/loop/asado_loop.duckdb
    table sovereign_daily (read-only): SOV_10Y_YIELD_PCT, country-specific
    10-year yields from 2005 (preferred over the T2 series, which gives every
    euro member the same yield).

OUTPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/panel_K{K}.parquet
    month-end feature panel (all dates; evaluation is what is window-gated)
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/eval_{window}_K{K}.json
    rank-IC table for the requested window

VERSION: 1.0
LAST UPDATED: 2026-11-17
AUTHOR: Claude (Fable 5.2) for Arjun Divecha

DEPENDENCIES: duckdb, pandas, numpy, scipy (ASADO venv)

USAGE:
  venv/bin/python experiments/2026_11_nonlinear_between_country/build_and_eval.py --K 26
  venv/bin/python experiments/2026_11_nonlinear_between_country/build_and_eval.py --K 26 --lockbox

NOTES:
- Gross returns, no cost or turnover penalty anywhere (house rule).
- Execution embargo: features use data through the business day BEFORE the
  month-end; the target return runs month-end to next month-end.
- Weekly (5-business-day) blocks, not days, because Asian equity closes and
  the New York currency close are hours apart and several local bond yields
  go days without printing.
- Universe: 29 markets = the 34 T2 buckets minus the three US buckets (no
  currency leg against the dollar) and the two hard dollar pegs (Hong Kong,
  Saudi Arabia).
=============================================================================
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
ASADO = HERE.parent.parent
WAREHOUSE = ASADO / "Data" / "asado.duckdb"
LOOPDB = ASADO / "Data" / "loop" / "asado_loop.duckdb"
OUT = HERE / "results"

EXCLUDE = {"U.S.", "NASDAQ", "US SmallCap", "Hong Kong", "Saudi Arabia"}
# 'Currency' is quoted USD-per-local for these, local-per-USD for the rest
# (verified 2026-11-17 from the sign of its correlation with USD equity return).
USD_PER_LOCAL = {"Australia", "U.K.", "France", "Germany", "Italy", "Spain",
                 "Netherlands", "Denmark"}
BLOCK = 5                       # business days per block
DESIGN_END = "2014-11-30"       # last DESIGN decision date (target = Dec 2014)
FIRST_DECISION = "2001-01-31"
FEATURES = ["MOM_USD", "MOM_LOC", "FXM", "CONF", "UNCONF", "GROWTH", "DISC",
            "RP", "MON", "CONF_MINUS_UNCONF", "GROWTH_MINUS_DISC", "AGREE_FX"]


def load_levels() -> dict[str, pd.DataFrame]:
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    d = con.sql("""select date, country, variable, value from t2_levels_daily
                   where variable in ('Tot Return Index','Currency','10Yr Bond')""").df()
    con.close()
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["date"].dt.dayofweek < 5]
    piv = {v: g.pivot(index="date", columns="country", values="value").sort_index()
           for v, g in d.groupby("variable")}
    lc = duckdb.connect(str(LOOPDB), read_only=True)
    s = lc.sql("select date, country, value from sovereign_daily "
               "where variable='SOV_10Y_YIELD_PCT'").df()
    lc.close()
    s["date"] = pd.to_datetime(s["date"])
    sov = s.pivot(index="date", columns="country", values="value").sort_index()
    idx = piv["Tot Return Index"].index
    y = piv["10Yr Bond"].reindex(idx)
    sov = sov.reindex(idx)
    for c in sov.columns:                       # country-specific yield wins where it exists
        if c in y.columns:
            y[c] = sov[c].combine_first(y[c])
    return {"tr": piv["Tot Return Index"].ffill(limit=5),
            "fx": piv["Currency"].reindex(idx).ffill(limit=5),
            "y": y.ffill(limit=5)}


def build_panel(K: int) -> pd.DataFrame:
    L = load_levels()
    countries = [c for c in L["tr"].columns if c not in EXCLUDE]
    tr, fx, y = L["tr"][countries], L["fx"][countries], L["y"].reindex(columns=countries)
    lr = np.log(tr).diff(BLOCK)                              # USD equity, block log return
    lf = np.log(fx).diff(BLOCK)
    for c in countries:                                      # + = local currency appreciates
        if c not in USD_PER_LOCAL:
            lf[c] = -lf[c]
    ll = lr - lf                                             # local-currency equity return
    dy = y.diff(BLOCK)
    lr = lr.where(lr.abs() < 0.7); ll = ll.where(ll.abs() < 0.7)

    days = tr.index
    month_ends = pd.Series(days, index=days).groupby([days.year, days.month]).max().values
    pos = {d: i for i, d in enumerate(days)}
    rows = []
    for j in range(len(month_ends) - 1):
        D, Dn = pd.Timestamp(month_ends[j]), pd.Timestamp(month_ends[j + 1])
        if D < pd.Timestamp(FIRST_DECISION):
            continue
        i_sig = pos[D] - 1                                   # embargo: stop one business day early
        idx = [i_sig - BLOCK * k for k in range(K)]
        if idx[-1] - BLOCK < 0:
            continue
        R, Lc, F, Y = (x.iloc[idx] for x in (lr, ll, lf, dy))
        ok = Lc.notna() & F.notna() & R.notna()
        n_ok = ok.sum()
        same_fx = (np.sign(Lc) * np.sign(F) > 0) & ok
        opp_fx = (np.sign(Lc) * np.sign(F) < 0) & ok
        yok = ok & Y.notna() & (Y != 0)
        same_y = (np.sign(Lc) * np.sign(Y) > 0) & yok
        opp_y = (np.sign(Lc) * np.sign(Y) < 0) & yok
        f = pd.DataFrame(index=countries)
        f["MOM_USD"] = R.where(ok).sum()
        f["MOM_LOC"] = Lc.where(ok).sum()
        f["FXM"] = F.where(ok).sum()
        f["CONF"] = Lc.where(same_fx).sum()
        f["UNCONF"] = Lc.where(opp_fx).sum()
        f["GROWTH"] = Lc.where(same_y).sum()
        f["DISC"] = Lc.where(opp_y).sum()
        f["RP"] = Lc.where(opp_y & same_fx).sum()
        f["MON"] = Lc.where(opp_y & opp_fx).sum()
        f["CONF_MINUS_UNCONF"] = f["CONF"] - f["UNCONF"]
        f["GROWTH_MINUS_DISC"] = f["GROWTH"] - f["DISC"]
        f["AGREE_FX"] = same_fx.sum() / n_ok.replace(0, np.nan)
        f["n_blocks"] = n_ok
        f["n_yblocks"] = yok.sum()
        f.loc[n_ok < int(0.9 * K)] = np.nan                  # need a near-complete window
        ybad = f["n_yblocks"] < int(0.6 * K)                 # bond features need live yields
        f.loc[ybad, ["GROWTH", "DISC", "RP", "MON", "GROWTH_MINUS_DISC"]] = np.nan
        f["fwd_ret"] = tr.loc[Dn] / tr.loc[D] - 1.0
        f["decision_date"] = D
        rows.append(f.reset_index(names="country"))
    return pd.concat(rows, ignore_index=True)


def nw_t(x: np.ndarray, lags: int = 3) -> float:
    x = x[~np.isnan(x)]
    n = len(x)
    if n < 12:
        return float("nan")
    e = x - x.mean()
    v = (e @ e) / n
    for l in range(1, lags + 1):
        v += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) / n
    return float(x.mean() / np.sqrt(v / n))


def evaluate(panel: pd.DataFrame, start: str, end: str, min_n: int = 15) -> pd.DataFrame:
    p = panel[(panel["decision_date"] >= start) & (panel["decision_date"] <= end)]
    out = []
    for feat in FEATURES:
        ics, tops, ns = [], [], []
        for D, g in p.groupby("decision_date"):
            g = g.dropna(subset=[feat, "fwd_ret"])
            if len(g) < min_n:
                continue
            ics.append(stats.spearmanr(g[feat], g["fwd_ret"]).statistic)
            q = max(1, len(g) // 5)
            gs = g.sort_values(feat)
            tops.append(gs["fwd_ret"].iloc[-q:].mean() - gs["fwd_ret"].iloc[:q].mean())
            ns.append(len(g))
        ics, tops = np.array(ics), np.array(tops)
        if len(ics) == 0:
            continue
        out.append({"feature": feat, "months": len(ics), "avg_n": round(float(np.mean(ns)), 1),
                    "mean_ic": round(float(np.nanmean(ics)), 4), "ic_nw_t": round(nw_t(ics), 2),
                    "pct_pos": round(float((ics > 0).mean()), 3),
                    "q5_minus_q1_ann": round(float(np.nanmean(tops) * 12), 4),
                    "q5q1_nw_t": round(nw_t(tops), 2)})
    return pd.DataFrame(out)


def prereg_committed() -> bool:
    pre = HERE / "PREREG.md"
    if not pre.exists():
        return False
    r = subprocess.run(["git", "-C", str(ASADO), "log", "--oneline", "-1", "--", str(pre)],
                       capture_output=True, text=True)
    dirty = subprocess.run(["git", "-C", str(ASADO), "status", "--porcelain", "--", str(pre)],
                           capture_output=True, text=True).stdout.strip()
    return bool(r.stdout.strip()) and not dirty


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--K", type=int, default=26, help="trailing 5-business-day blocks")
    ap.add_argument("--lockbox", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    panel = build_panel(a.K)
    tmp = OUT / f"panel_K{a.K}.parquet.tmp"
    panel.to_parquet(tmp); tmp.replace(OUT / f"panel_K{a.K}.parquet")
    if a.lockbox:
        if not prereg_committed():
            print("REFUSED: --lockbox needs a committed, unmodified PREREG.md in this directory.")
            return 2
        window, start, end = "lockbox", "2014-12-01", "2100-01-01"
    else:
        window, start, end = "design", FIRST_DECISION, DESIGN_END
    res = evaluate(panel, start, end)
    pd.set_option("display.width", 200)
    print(f"\n=== {window.upper()} window | K={a.K} blocks ({a.K * BLOCK} business days) ===")
    print(res.to_string(index=False))
    (OUT / f"eval_{window}_K{a.K}.json").write_text(res.to_json(orient="records", indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
