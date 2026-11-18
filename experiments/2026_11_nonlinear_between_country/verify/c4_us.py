#!/usr/bin/env python3
"""c4_us.py - verifier follow-up to check 4: how much of the IC runs through the three US
buckets (U.S., NASDAQ, US SmallCap), on both the index and the synchronous-ETF builds, and
how much is a persistent country tilt. Inputs: vlib.py DuckDBs (read-only),
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_index.pkl
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_etf.pkl
Outputs: stdout only."""
import sys, warnings, numpy as np, pandas as pd
from pathlib import Path
from scipy import stats
warnings.filterwarnings("ignore")
H = Path(__file__).parent; sys.path.insert(0, str(H)); import vlib as V
lv = V.index_levels(); el = V.etf_levels()
US3 = ["U.S.", "NASDAQ", "US SmallCap"]
for name, L, P in (("INDEX", lv, pd.read_pickle(H / "panel_index.pkl")), ("ETF", el, pd.read_pickle(H / "panel_etf.pkl"))):
    print(f"===== {name} =====")
    for drop in (["NASDAQ"], ["US SmallCap"], ["U.S."], ["NASDAQ", "US SmallCap"], ["U.S.", "NASDAQ"], ["U.S.", "US SmallCap"], US3):
        print(f"drop {'+'.join(drop):<28} rebuild   ", V.summ(V.ic_series(V.signal_panel(L.drop(columns=drop), cap=0.35))))
    # signal on full 34, evaluated excluding US names
    print(f"full-34 signal, eval ex-NASDAQ+SC         ", V.summ(V.ic_series(P[~P.country.isin(["NASDAQ", "US SmallCap"])])))
    print(f"full-34 signal, eval ex-all-US            ", V.summ(V.ic_series(P[~P.country.isin(US3)])))
    # merge US into one bucket = equal-weight average of the three daily returns
    Lm = L.drop(columns=US3).copy()
    r = np.log(L[US3].ffill(limit=5)).diff().mean(axis=1)
    Lm["US_avg"] = np.exp(r.fillna(0).cumsum())
    Lm.loc[L[US3].isna().all(axis=1), "US_avg"] = np.nan
    print(f"US merged into 1 EW bucket                ", V.summ(V.ic_series(V.signal_panel(Lm, cap=0.35))))
    # persistence: subtract each country's trailing 36m mean signal rank (no look-ahead)
    P = P.sort_values("D").copy()
    P["rk"] = P.groupby("D").WR_RES.rank(pct=True)
    P["rk_trail"] = P.groupby("country").rk.transform(lambda s: s.shift(1).rolling(36, min_periods=24).mean())
    P["rk_dev"] = P.rk - P.rk_trail
    print(f"signal minus trailing-36m country mean    ", V.summ(V.ic_series(P, feat="rk_dev")))
    print(f"trailing-36m country mean alone           ", V.summ(V.ic_series(P, feat="rk_trail")))
    lb = P[(P.D >= V.LB_START) & (P.D <= V.LB_END)]
    piv = lb.pivot(index="D", columns="country", values="rk")
    ac = [stats.spearmanr(piv.iloc[i], piv.iloc[i + 12], nan_policy="omit").statistic for i in range(len(piv) - 12)]
    print(f"12m x-sec rank autocorr of signal (lockbox): {np.nanmean(ac):.3f}")
    print("mean signal pct-rank of US buckets by year:")
    print(lb[lb.country.isin(US3)].groupby([lb.D.dt.year, "country"]).rk.mean().unstack().round(2).T.to_string())
