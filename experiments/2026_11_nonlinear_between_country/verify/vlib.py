#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/verify/vlib.py
=============================================================================
DESCRIPTION:
Independent re-implementation (written by the verifier, NOT importing
path_shape.py / lockbox_report.py / build_and_eval.py) of the "days won"
WR_RES country signal from PREREG.md, plus the IC / Newey-West helpers used by
the falsification checks in run_checks.py.

INPUT FILES (opened read_only=True, never written):
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily, variable 'Tot Return Index'
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/loop/asado_loop.duckdb
    tables etf_total_return_daily, etf_t2_map
OUTPUT FILES: none (library).
VERSION: 1.0  LAST UPDATED: 2026-11-17  AUTHOR: verifier (Claude) for Arjun Divecha
DEPENDENCIES: duckdb, pandas, numpy, scipy (ASADO venv)
=============================================================================
"""
from __future__ import annotations
import duckdb, numpy as np, pandas as pd
from scipy import stats

WH = "/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb"
LOOP = "/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/loop/asado_loop.duckdb"
LB_START, LB_END = pd.Timestamp("2014-12-01"), pd.Timestamp("2026-09-30")
REGION = {}
for c in ["Australia", "ChinaA", "ChinaH", "Hong Kong", "India", "Indonesia", "Japan", "Korea",
          "Malaysia", "Philippines", "Singapore", "Taiwan", "Thailand", "Vietnam"]:
    REGION[c] = "APAC"
for c in ["Denmark", "France", "Germany", "Italy", "Netherlands", "Poland", "Saudi Arabia",
          "South Africa", "Spain", "Sweden", "Switzerland", "Turkey", "U.K."]:
    REGION[c] = "EMEA"
for c in ["Brazil", "Canada", "Chile", "Mexico", "NASDAQ", "U.S.", "US SmallCap"]:
    REGION[c] = "AMER"
EM = {"Brazil", "Chile", "ChinaA", "ChinaH", "India", "Indonesia", "Korea", "Malaysia", "Mexico",
      "Philippines", "Poland", "South Africa", "Taiwan", "Thailand", "Turkey", "Vietnam", "Saudi Arabia"}


def index_levels() -> pd.DataFrame:
    c = duckdb.connect(WH, read_only=True)
    d = c.sql("select date, country, value from t2_levels_daily where variable='Tot Return Index'").df()
    c.close()
    d["date"] = pd.to_datetime(d["date"])
    p = d.pivot(index="date", columns="country", values="value").sort_index()
    p = p.where(p > 0)                       # pre-inception zeros -> missing
    return p[p.index.dayofweek < 5]


def etf_levels(by_country=True) -> pd.DataFrame:
    c = duckdb.connect(LOOP, read_only=True)
    e = c.sql("select date, ticker, adj_close from etf_total_return_daily").df()
    m = dict(c.sql("select country, etf_primary from etf_t2_map").fetchall())
    c.close()
    e["date"] = pd.to_datetime(e["date"])
    p = e.pivot(index="date", columns="ticker", values="adj_close").sort_index()
    p = p[p.index.dayofweek < 5]
    if by_country:
        p = pd.DataFrame({cty: p[t] for cty, t in m.items() if t in p.columns})
    return p


def month_ends(idx: pd.DatetimeIndex) -> list:
    s = pd.Series(idx, index=idx)
    return list(s.groupby([idx.year, idx.month]).max())


def rank_resid(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    ry, rx = stats.rankdata(y), stats.rankdata(x)
    b = np.polyfit(rx, ry, 1)
    return ry - np.polyval(b, rx)


def signal_panel(levels: pd.DataFrame, N=250, lag=1, min_frac=0.8, cap=None,
                 groups: dict | None = None, fwd_levels: pd.DataFrame | None = None,
                 fwd_skip=0, extra=False) -> pd.DataFrame:
    """Month-end panel. Window = N business days ending `lag` business days
    before D. groups: optional {country: group} -> median taken within group.
    fwd_levels: levels to mark the forward return on (default = levels);
    forward return from (D + fwd_skip bdays) to next month-end."""
    lv = levels.ffill(limit=5)
    lr = np.log(lv).diff()
    if cap is not None:
        lr = lr.where(lr.abs() < cap)
    traded = lr.notna() & (lr != 0)
    lrt = lr.where(traded)
    if groups is None:
        med = lrt.median(axis=1)
        rel = lrt.sub(med, axis=0)
    else:
        rel = lrt.copy()
        for g in set(groups.values()):
            cols = [c for c in lrt.columns if groups.get(c) == g]
            rel[cols] = lrt[cols].sub(lrt[cols].median(axis=1), axis=0)
    days = lv.index
    pos = {d: i for i, d in enumerate(days)}
    me = month_ends(days)
    fl = (fwd_levels if fwd_levels is not None else levels).ffill(limit=5)
    fl = fl.reindex(days.union(fl.index)).ffill(limit=5)
    rows = []
    REL, LR, T = rel.to_numpy(), lrt.to_numpy(), traded.to_numpy()
    for j in range(len(me) - 1):
        D, Dn = me[j], me[j + 1]
        e = pos[D] - lag
        s = e - N + 1
        if s < 1:
            continue
        r, t, x = REL[s:e + 1], T[s:e + 1], LR[s:e + 1]
        nt = t.sum(0)
        ok = nt >= min_frac * N
        WR = np.where(t & (r > 0), 1, 0).sum(0) / np.maximum(nt, 1) - 0.5
        RR = np.nansum(np.where(t, r, np.nan), 0)
        f = pd.DataFrame({"country": lv.columns, "WR": WR, "RR": RR, "ok": ok})
        if extra:
            xx = np.where(t, x, np.nan)
            f["VOL"] = np.nanstd(xx, 0)
            f["R250"] = np.nansum(xx, 0)
            e20 = LR[pos[D] - 19:pos[D] + 1]       # 20d return ending AT D (STR)
            f["R20"] = np.nansum(e20, 0)
            f["R20_lag"] = np.nansum(LR[e - 19:e + 1], 0)
            med = np.nanmedian(np.where(t, x, np.nan), axis=1)
            betas = []
            for k in range(x.shape[1]):
                m_ = t[:, k] & ~np.isnan(med)
                betas.append(np.polyfit(med[m_], x[m_, k], 1)[0] if m_.sum() > 50 else np.nan)
            f["BETA"] = betas
            f["SKEW"] = [stats.skew(r[t[:, k], k]) if t[:, k].sum() > 50 else np.nan
                         for k in range(r.shape[1])]
        f.loc[~f.ok, ["WR", "RR"]] = np.nan
        v = f.dropna(subset=["WR", "RR"])
        f["WR_RES"] = np.nan
        if len(v) >= 20:
            f.loc[v.index, "WR_RES"] = rank_resid(v.WR.to_numpy(), v.RR.to_numpy())
        Ds = days[pos[D] + fwd_skip] if fwd_skip else D
        a, b = fl.loc[Ds].reindex(lv.columns), fl.loc[Dn].reindex(lv.columns)
        f["fwd"] = (b / a - 1).to_numpy()
        f["D"] = D
        rows.append(f)
    return pd.concat(rows, ignore_index=True)


def nw_t(x, lags=3):
    x = np.asarray(x, float); x = x[~np.isnan(x)]; n = len(x)
    e = x - x.mean(); v = e @ e / n
    for l in range(1, lags + 1):
        v += 2 * (1 - l / (lags + 1)) * (e[l:] @ e[:-l]) / n
    return x.mean() / np.sqrt(v / n)


def ic_series(p, feat="WR_RES", ret="fwd", min_n=20, demean_by=None, start=LB_START, end=LB_END):
    p = p[(p.D >= start) & (p.D <= end)]
    out = {}
    for D, g in p.groupby("D"):
        g = g.dropna(subset=[feat, ret])
        if len(g) < min_n:
            continue
        x, y = g[feat], g[ret]
        if demean_by is not None:
            k = g.country.map(demean_by)
            x = x - x.groupby(k).transform("mean"); y = y - y.groupby(k).transform("mean")
        out[D] = stats.spearmanr(x, y).statistic
    return pd.Series(out)


def summ(s: pd.Series) -> str:
    h = len(s) // 2
    return (f"IC {s.mean():+.4f}  NW-t {nw_t(s.values):.2f}  pos {np.mean(s > 0):.0%}  n={len(s)}  "
            f"halves {s.iloc[:h].mean():+.4f}/{s.iloc[h:].mean():+.4f}")
