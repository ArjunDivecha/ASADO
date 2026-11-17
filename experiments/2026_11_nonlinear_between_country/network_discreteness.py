#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/network_discreteness.py
=============================================================================

DESCRIPTION:
Frog-in-the-pan across the trade network. The house's network family asks
whether a country catches up to its trade partners: signal = partners'
trade-weighted trailing return minus the country's own. That is linear in
the partner's return — a partner that gained 6% in one gap-up day counts
the same as one that gained 6% in twenty quiet steps.

Limited-attention theory says they should NOT count the same. A big jump is
salient and gets priced into the neighbours at once; a slow steady drift
goes unnoticed and is priced in late. So the catch-up should come from
partners whose move arrived CONTINUOUSLY, not from partners whose move
arrived in JUMPS. This script splits the linear partner gap into those two
pieces (they sum exactly to the linear gap) and measures each one's
rank correlation with the country's next return.

Partner j's move over the window is classed by information discreteness
(Da, Gurun, Warachka 2014):  ID_j = sign(R_j) * (share of down days -
share of up days).  Low ID = many small same-direction days = continuous.
A partner is "continuous" at a date when its ID is at or below that date's
cross-country median, else "jumpy". A second, independent split uses size:
"big" when |R_j| exceeds one trailing standard deviation for that window.

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily, variable 'Tot Return Index' (USD total return)
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/loop/asado_loop.duckdb
    table graph_edge_vintages (edge_type 'trade' / 'bank'; point-in-time,
    each vintage applies from its publication-lagged applies_from date)

OUTPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/netdisc_panel_{edge}_N{N}_{freq}.parquet
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/netdisc_eval_{window}_{edge}_N{N}_{freq}.json

VERSION: 1.0
LAST UPDATED: 2026-11-17
AUTHOR: Claude (Fable 5.2) for Arjun Divecha

DEPENDENCIES: duckdb, pandas, numpy, scipy (ASADO venv)

USAGE:
  venv/bin/python experiments/2026_11_nonlinear_between_country/network_discreteness.py --edge trade --N 20 --freq M
  ... --freq W   (weekly decisions, next-5-business-day return)
  ... --lockbox  (refused unless PREREG.md is committed)

NOTES:
- Gross returns; no cost or turnover penalty (house rule).
- One-business-day execution embargo: the signal window ends the business
  day before the decision date; the forward return starts at the decision
  date close.
- ChinaH uses ChinaA's trade row; NASDAQ and US SmallCap use the U.S. row.
  Taiwan has no focal trade row (not in IMF DOTS) and drops out as a focal.
=============================================================================
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from build_and_eval import (ASADO, WAREHOUSE, LOOPDB, OUT, DESIGN_END, FIRST_DECISION,  # noqa: E402
                            nw_t, prereg_committed)
from scipy import stats  # noqa: E402

ALIAS = {"ChinaH": "ChinaA", "NASDAQ": "U.S.", "US SmallCap": "U.S."}
FEATURES = ["LIN_GAP", "GAP_CONT", "GAP_JUMP", "GAP_SMALL", "GAP_BIG",
            "CONT_MINUS_JUMP", "OWN_REV", "OWN_ID"]


def load() -> tuple[pd.DataFrame, list[tuple[pd.Timestamp, pd.DataFrame]]]:
    con = duckdb.connect(str(WAREHOUSE), read_only=True)
    d = con.sql("select date, country, value from t2_levels_daily "
                "where variable='Tot Return Index'").df()
    con.close()
    d["date"] = pd.to_datetime(d["date"])
    d = d[d["date"].dt.dayofweek < 5]
    tr = d.pivot(index="date", columns="country", values="value").sort_index().ffill(limit=5)
    return tr


def load_edges(edge: str, countries: list[str]) -> list[tuple[pd.Timestamp, np.ndarray]]:
    lc = duckdb.connect(str(LOOPDB), read_only=True)
    e = lc.sql(f"select applies_from, vintage_end, focal, neighbor, weight "
               f"from graph_edge_vintages where edge_type='{edge}'").df()
    lc.close()
    e["applies_from"] = pd.to_datetime(e["applies_from"])
    out = []
    for af, g in e.sort_values("vintage_end").groupby("applies_from"):
        w = g.pivot_table(index="focal", columns="neighbor", values="weight", aggfunc="last")
        W = pd.DataFrame(0.0, index=countries, columns=countries)
        for c in countries:
            src = ALIAS.get(c, c)
            if src not in w.index:
                continue
            row = w.loc[src].dropna()
            for nb, val in row.items():
                if nb in W.columns and nb != c and ALIAS.get(nb, nb) != src:
                    W.loc[c, nb] = val
        # a neighbour that is itself an alias target also feeds its aliases' columns? No:
        # ChinaH / NASDAQ / US SmallCap are never neighbours in the source, so they
        # contribute no partner signal; only their parents do.
        v = W.to_numpy()
        rs = v.sum(axis=1, keepdims=True)
        out.append((pd.Timestamp(af), np.divide(v, rs, out=np.zeros_like(v), where=rs > 0)))
    return out


def build(edge: str, N: int, freq: str) -> pd.DataFrame:
    tr = load()
    countries = list(tr.columns)
    vint = load_edges(edge, countries)
    lr = np.log(tr).diff()
    lr = lr.where(lr.abs() < 0.35)
    days = tr.index
    pos = {d: i for i, d in enumerate(days)}
    if freq == "M":
        dec = pd.Series(days, index=days).groupby([days.year, days.month]).max().values
        fwd_of = lambda j: dec[j + 1] if j + 1 < len(dec) else None
    else:
        dec = days[days.dayofweek == 2].values                        # Wednesdays
        fwd_of = lambda j: (days[pos[pd.Timestamp(dec[j])] + 5]
                            if pos[pd.Timestamp(dec[j])] + 5 < len(days) else None)
    sd = lr.rolling(252, min_periods=120).std() * np.sqrt(N)          # window-scaled vol
    X = lr.to_numpy()
    rows = []
    for j in range(len(dec)):
        D = pd.Timestamp(dec[j]); Dn = fwd_of(j)
        if Dn is None or D < pd.Timestamp(FIRST_DECISION):
            continue
        i1 = pos[D] - 1                                               # embargo
        i0 = i1 - N + 1
        if i0 < 260:
            continue
        w = [W for af, W in vint if af <= D]
        if not w:
            continue
        W = w[-1]
        win = X[i0:i1 + 1]                                            # N x C daily log returns
        valid = np.isfinite(win).sum(axis=0) >= int(0.8 * N)
        R = np.nansum(win, axis=0)
        up = np.nansum(win > 0, axis=0) / np.maximum(np.isfinite(win).sum(axis=0), 1)
        dn = np.nansum(win < 0, axis=0) / np.maximum(np.isfinite(win).sum(axis=0), 1)
        ID = np.sign(R) * (dn - up)
        R = np.where(valid, R, np.nan); ID = np.where(valid, ID, np.nan)
        med = np.nanmedian(ID)
        cont = (ID <= med) & valid
        jump = (ID > med) & valid
        s = sd.iloc[i1].to_numpy()
        big = (np.abs(R) > s) & valid & np.isfinite(s)
        small = (np.abs(R) <= s) & valid & np.isfinite(s)
        Rz = np.nan_to_num(R)
        Wv = W * valid[None, :]                                       # drop invalid partners
        rs = Wv.sum(axis=1, keepdims=True)
        Wn = np.divide(Wv, rs, out=np.zeros_like(Wv), where=rs > 0)
        own = R[:, None]
        diff = Rz[None, :] - np.nan_to_num(own)                       # partner minus own
        f = pd.DataFrame({"country": countries})
        f["LIN_GAP"] = (Wn * diff).sum(axis=1)
        f["GAP_CONT"] = (Wn * diff * cont[None, :]).sum(axis=1)
        f["GAP_JUMP"] = (Wn * diff * jump[None, :]).sum(axis=1)
        f["GAP_SMALL"] = (Wn * diff * small[None, :]).sum(axis=1)
        f["GAP_BIG"] = (Wn * diff * big[None, :]).sum(axis=1)
        f["CONT_MINUS_JUMP"] = f["GAP_CONT"] - f["GAP_JUMP"]
        f["OWN_REV"] = -R
        f["OWN_ID"] = -ID                                             # continuous own move
        bad = (~valid) | (rs[:, 0] <= 0)
        f.loc[bad, ["LIN_GAP", "GAP_CONT", "GAP_JUMP", "GAP_SMALL", "GAP_BIG",
                    "CONT_MINUS_JUMP"]] = np.nan
        f.loc[~valid, ["OWN_REV", "OWN_ID"]] = np.nan
        f["fwd_ret"] = (tr.loc[pd.Timestamp(Dn)] / tr.loc[D] - 1.0).to_numpy()
        f["decision_date"] = D
        rows.append(f)
    return pd.concat(rows, ignore_index=True)


def evaluate(panel: pd.DataFrame, start: str, end: str, lags: int) -> pd.DataFrame:
    p = panel[(panel["decision_date"] >= start) & (panel["decision_date"] <= end)]
    out = []
    for feat in FEATURES:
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
    ap.add_argument("--edge", default="trade", choices=["trade", "bank"])
    ap.add_argument("--N", type=int, default=20, help="signal window, business days")
    ap.add_argument("--freq", default="M", choices=["M", "W"])
    ap.add_argument("--lockbox", action="store_true")
    a = ap.parse_args()
    OUT.mkdir(exist_ok=True)
    panel = build(a.edge, a.N, a.freq)
    tag = f"{a.edge}_N{a.N}_{a.freq}"
    tmp = OUT / f"netdisc_panel_{tag}.parquet.tmp"
    panel.to_parquet(tmp); tmp.replace(OUT / f"netdisc_panel_{tag}.parquet")
    if a.lockbox:
        if not prereg_committed():
            print("REFUSED: --lockbox needs a committed, unmodified PREREG.md in this directory.")
            return 2
        window, start, end = "lockbox", "2014-12-01", "2100-01-01"
    else:
        window, start, end = "design", FIRST_DECISION, DESIGN_END
    res = evaluate(panel, start, end, lags=3 if a.freq == "M" else 4)
    pd.set_option("display.width", 200)
    print(f"\n=== {window.upper()} | edge={a.edge} N={a.N}d freq={a.freq} ===")
    print(res.to_string(index=False))
    (OUT / f"netdisc_eval_{window}_{tag}.json").write_text(res.to_json(orient="records", indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
