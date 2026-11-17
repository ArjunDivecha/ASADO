#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/lockbox_report.py
=============================================================================

DESCRIPTION:
The one-shot evaluation of the "days won" signal defined in PREREG.md.

Each month, for each of the 34 country markets, count over the trailing 250
business days the share of days the market beat that day's cross-country
median return ("days won"), and its cumulative return over that median
("margin of victory"). The signal is the part of days-won that the margin
does not explain: a market that wins most days by a little scores high, a
market that got the same margin from a few big days scores low. Then ask
whether the high scorers beat the low scorers over the next month.

This script runs the registered primary test and the registered secondary
measurements on ONE window and prints a verdict by the registered rule.
  --window design    2001-01 .. 2014-11 decision dates (open; used to prove
                     the code path before the lockbox is touched)
  --window lockbox   2014-12 .. 2026-09 decision dates (refused unless
                     PREREG.md is committed and unmodified)

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily: 'Tot Return Index' (USD total-return index),
    'Currency', '10Yr Bond'
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/loop/asado_loop.duckdb
    tables etf_total_return_daily (US-listed ETF adjusted closes),
    etf_t2_map (country -> primary ETF), sovereign_daily

OUTPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/report_{window}.json
    every registered statistic plus the gate results and verdict
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/p1_portfolio_monthly_{window}.csv
    monthly returns of the top-7 book, bottom-7 book and equal-weight
    benchmark, on index returns and on ETF returns, for that window only

VERSION: 1.0
LAST UPDATED: 2026-11-17
AUTHOR: Claude (Fable 5.2) for Arjun Divecha

DEPENDENCIES: duckdb, pandas, numpy, scipy (ASADO venv)

USAGE:
  venv/bin/python experiments/2026_11_nonlinear_between_country/lockbox_report.py --window design
  venv/bin/python experiments/2026_11_nonlinear_between_country/lockbox_report.py --window lockbox

NOTES:
- Gross returns; no cost or turnover penalty (house rule).
- One-business-day embargo between the end of the signal window and the
  decision date; forward return runs decision-date close to next month-end.
- The lockbox ends at the 2026-09-30 decision date so the last target month
  (October 2026) is complete.
=============================================================================
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
from scipy import stats

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_and_eval as B      # noqa: E402
import path_shape as PS         # noqa: E402

WINDOWS = {"design": (B.FIRST_DECISION, B.DESIGN_END),
           "lockbox": ("2014-12-01", "2026-09-30")}
EM = {"Brazil", "Chile", "ChinaA", "ChinaH", "India", "Indonesia", "Korea", "Malaysia",
      "Mexico", "Philippines", "Poland", "South Africa", "Taiwan", "Thailand", "Turkey",
      "Vietnam", "Saudi Arabia"}
TOP = 7


def etf_forward(decisions: pd.DatetimeIndex) -> pd.DataFrame:
    """Next-month ETF total return per country for each decision date."""
    lc = duckdb.connect(str(B.LOOPDB), read_only=True)
    e = lc.sql("select date, ticker, adj_close from etf_total_return_daily").df()
    m = lc.sql("select country, etf_primary from etf_t2_map").df()
    lc.close()
    e["date"] = pd.to_datetime(e["date"])
    px = e.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    px = px[px.index.dayofweek < 5].ffill(limit=5)
    rows = []
    dl = list(decisions)
    for j in range(len(dl) - 1):
        D, Dn = dl[j], dl[j + 1]
        a = px.reindex([D, Dn], method="ffill", tolerance=pd.Timedelta(days=5))
        r = a.iloc[1] / a.iloc[0] - 1.0
        rows.append(pd.DataFrame({"decision_date": D, "country": m["country"],
                                  "etf_fwd": m["etf_primary"].map(r).to_numpy()}))
    return pd.concat(rows, ignore_index=True)


def month_ends() -> pd.DatetimeIndex:
    tr = PS.load_tr()
    d = tr.index
    return pd.DatetimeIndex(pd.Series(d, index=d).groupby([d.year, d.month]).max().values)


def add_skew(panel: pd.DataFrame, N: int) -> pd.DataFrame:
    """Add NEG_SKEW (minus the skewness of daily pack-relative returns) and
    WR_RES_exSKEW (days-won signal with skewness ranked out)."""
    tr = PS.load_tr()
    lr = np.log(tr).diff(); lr = lr.where(lr.abs() < 0.35)
    traded = lr.notna() & (lr != 0)
    rel = lr.sub(lr.where(traded).median(axis=1), axis=0).where(traded)
    pos = {d: i for i, d in enumerate(tr.index)}
    out = []
    for D, g in panel.groupby("decision_date"):
        i1 = pos[D] - 1
        sk = rel.iloc[i1 - N + 1:i1 + 1].skew()
        g = g.copy()
        g["NEG_SKEW"] = -g["country"].map(sk).to_numpy()
        g.loc[g["WR_RES"].isna(), "NEG_SKEW"] = np.nan
        v = g.dropna(subset=["WR_RES", "NEG_SKEW"])
        g["WR_RES_exSKEW"] = np.nan
        if len(v) >= 20:
            x, s = v["WR_RES"].rank().to_numpy(), v["NEG_SKEW"].rank().to_numpy()
            b = np.cov(x, s)[0, 1] / np.var(s, ddof=1)
            g.loc[v.index, "WR_RES_exSKEW"] = (x - x.mean()) - b * (s - s.mean())
        out.append(g)
    return pd.concat(out, ignore_index=True)


def ic_stats(p: pd.DataFrame, feat: str, ret: str = "fwd_ret", lags: int = 3,
             neutral: bool = False, min_n: int = 20) -> dict:
    ics, dates = [], []
    for D, g in p.groupby("decision_date"):
        g = g.dropna(subset=[feat, ret])
        if len(g) < min_n:
            continue
        x, y = g[feat], g[ret]
        if neutral:
            em = g["country"].isin(EM)
            x = x - x.groupby(em).transform("mean"); y = y - y.groupby(em).transform("mean")
        ics.append(stats.spearmanr(x, y).statistic); dates.append(D)
    a = np.array(ics)
    if len(a) == 0:
        return {"periods": 0}
    h = len(a) // 2
    return {"periods": int(len(a)), "mean_ic": round(float(a.mean()), 4),
            "nw_t": round(B.nw_t(a, lags), 2), "pct_pos": round(float((a > 0).mean()), 3),
            "first_half_ic": round(float(a[:h].mean()), 4),
            "second_half_ic": round(float(a[h:].mean()), 4),
            "first_date": str(dates[0].date()), "last_date": str(dates[-1].date())}


def book(p: pd.DataFrame, feat: str, ret: str) -> pd.DataFrame:
    rows = []
    for D, g in p.groupby("decision_date"):
        g = g.dropna(subset=[feat, ret])
        if len(g) < 20:
            continue
        gs = g.sort_values(feat)
        rows.append({"decision_date": D, "top": gs[ret].iloc[-TOP:].mean(),
                     "bottom": gs[ret].iloc[:TOP].mean(), "ew": g[ret].mean(), "n": len(g),
                     "top_names": ",".join(gs["country"].iloc[-TOP:])})
    return pd.DataFrame(rows)


def book_stats(b: pd.DataFrame) -> dict:
    ex = (b["top"] - b["ew"]).to_numpy(); ls = (b["top"] - b["bottom"]).to_numpy()
    cagr = lambda r: float((1 + r).prod() ** (12 / len(r)) - 1)
    return {"months": int(len(b)), "top_cagr": round(cagr(b["top"]), 4),
            "ew_cagr": round(cagr(b["ew"]), 4), "bottom_cagr": round(cagr(b["bottom"]), 4),
            "top_minus_ew_ann": round(float(ex.mean() * 12), 4),
            "top_minus_ew_nw_t": round(B.nw_t(ex, 3), 2),
            "top_minus_bottom_ann": round(float(ls.mean() * 12), 4),
            "top_minus_bottom_nw_t": round(B.nw_t(ls, 3), 2),
            "pct_months_top_beats_ew": round(float((ex > 0).mean()), 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--window", required=True, choices=list(WINDOWS))
    a = ap.parse_args()
    if a.window == "lockbox" and not B.prereg_committed():
        print("REFUSED: lockbox needs a committed, unmodified PREREG.md in this directory.")
        return 2
    start, end = WINDOWS[a.window]
    cut = lambda df: df[(df["decision_date"] >= start) & (df["decision_date"] <= end)].copy()
    B.OUT.mkdir(exist_ok=True)

    # ---- primary: WR_RES, N=250, monthly ---------------------------------
    p250 = add_skew(cut(PS.build(250, "M")), 250)
    etf = etf_forward(month_ends())
    p250 = p250.merge(etf, on=["decision_date", "country"], how="left")
    rep: dict = {"window": a.window, "start": start, "end": end}
    P = rep["primary_WR_RES_N250_monthly"] = {
        "ic": ic_stats(p250, "WR_RES"),
        "ic_em_dm_neutral": ic_stats(p250, "WR_RES", neutral=True),
        "book_index": book_stats(book(p250, "WR_RES", "fwd_ret")),
        "ic_etf_marked": ic_stats(p250, "WR_RES", ret="etf_fwd"),
        "book_etf": book_stats(book(p250, "WR_RES", "etf_fwd")),
    }
    g1 = P["ic"]["mean_ic"] > 0 and P["ic"]["nw_t"] >= 2.0
    g2 = P["book_index"]["top_minus_ew_ann"] > 0
    g3 = P["ic"]["first_half_ic"] > 0 and P["ic"]["second_half_ic"] > 0
    g4 = P["ic_em_dm_neutral"]["mean_ic"] > 0
    g5 = P["book_etf"]["top_minus_ew_ann"] > 0
    gates = {"G1_ic_positive_t_ge_2": bool(g1), "G2_top7_beats_ew_index": bool(g2),
             "G3_both_halves_positive": bool(g3), "G4_em_dm_neutral_positive": bool(g4),
             "G5_top7_beats_ew_on_etfs": bool(g5)}
    ic, t = P["ic"]["mean_ic"], P["ic"]["nw_t"]
    if ic <= 0 or t < 1.0:
        verdict = "DEAD"
    elif all(gates.values()):
        verdict = "WATCH"
    else:
        verdict = "WEAK"
    rep["gates"], rep["verdict"] = gates, verdict

    # ---- registered secondaries (descriptive; no verdict weight) ---------
    S = rep["secondary"] = {}
    for f in ("NEG_SKEW", "WR_RES_exSKEW", "CONSIST", "JUMP", "R", "WR"):
        S[f"{f}_N250_monthly"] = ic_stats(p250, f)
    p120 = cut(PS.build(120, "M"))
    S["WR_RES_N120_monthly"] = ic_stats(p120, "WR_RES")
    pw = cut(PS.build(250, "W"))
    S["WR_RES_N250_weekly_5d"] = ic_stats(pw, "WR_RES", lags=4)
    fx = cut(B.build_panel(52))
    S["AGREE_FX_K52_monthly"] = ic_stats(fx, "AGREE_FX", min_n=15)
    S["AGREE_FX_K52_monthly_em_dm_neutral"] = ic_stats(fx, "AGREE_FX", neutral=True, min_n=15)

    # ---- outputs ----------------------------------------------------------
    bi = book(p250, "WR_RES", "fwd_ret").rename(columns={"top": "top_index", "bottom": "bottom_index",
                                                           "ew": "ew_index"})
    be = book(p250, "WR_RES", "etf_fwd")[["decision_date", "top", "bottom", "ew", "n"]].rename(
        columns={"top": "top_etf", "bottom": "bottom_etf", "ew": "ew_etf", "n": "n_etf"})
    port = bi.merge(be, on="decision_date", how="left")
    port.to_csv(B.OUT / f"p1_portfolio_monthly_{a.window}.csv", index=False)
    (B.OUT / f"report_{a.window}.json").write_text(json.dumps(rep, indent=1))
    print(json.dumps(rep, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
