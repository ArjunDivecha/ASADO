#!/usr/bin/env python3
"""c3_timezone.py - verifier check 3 (time-zone artefact) and check 4 (concentration).
Builds WR_RES from US-listed ETF daily returns (synchronous closes) and marks on ETFs;
region-neutral / within-region-median variants on the index; leave-one-out; US collapse;
calendar years. Inputs: vlib.py DuckDBs (read-only) and
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_index.pkl
Outputs: stdout; /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_etf.pkl"""
import sys, warnings, numpy as np, pandas as pd
from pathlib import Path
warnings.filterwarnings("ignore")
H = Path(__file__).parent; sys.path.insert(0, str(H)); import vlib as V
lv = V.index_levels(); el = V.etf_levels()
pe = V.signal_panel(el, cap=0.35, extra=True); pe.to_pickle(H / "panel_etf.pkl")
print("ETF signal, ETF target (sync)  ", V.summ(V.ic_series(pe)))
print("   avg names/month             ", pe[(pe.D >= V.LB_START) & (pe.D <= V.LB_END)].dropna(subset=["WR_RES", "fwd"]).groupby("D").size().mean())
for lag in (5, 21):
    print(f"ETF sync, lag {lag:>2}              ", V.summ(V.ic_series(V.signal_panel(el, cap=0.35, lag=lag))))
print("ETF signal, INDEX target       ", V.summ(V.ic_series(V.signal_panel(el, cap=0.35, fwd_levels=lv))))
pi = pd.read_pickle(H / "panel_index.pkl")
print("INDEX signal, INDEX target     ", V.summ(V.ic_series(pi)))
print("INDEX signal, ETF target       ", V.summ(V.ic_series(V.signal_panel(lv, cap=0.35, fwd_levels=el))))
# rank correlation of the two signals
m = pi.merge(pe, on=["D", "country"], suffixes=("_i", "_e"))
m = m[(m.D >= V.LB_START) & (m.D <= V.LB_END)].dropna(subset=["WR_RES_i", "WR_RES_e"])
print("mean x-sec Spearman(index WR_RES, ETF WR_RES):",
      round(m.groupby("D").apply(lambda g: g.WR_RES_i.corr(g.WR_RES_e, method="spearman")).mean(), 3))
# weekly-return version on index (5-day blocks, reduces async)
print("\n-- index, regions --")
print("region-neutral IC (global sig)  ", V.summ(V.ic_series(pi, demean_by=V.REGION)))
pg = V.signal_panel(lv, cap=0.35, groups=V.REGION)
print("within-region median signal, region-neutral IC ", V.summ(V.ic_series(pg, demean_by=V.REGION)))
for r in ("APAC", "EMEA", "AMER"):
    sub = pi[pi.country.map(V.REGION) == r]
    subg = pg[pg.country.map(V.REGION) == r]
    print(f"  {r}: global sig IC within region ", V.summ(V.ic_series(sub, min_n=5)))
    print(f"  {r}: region-median sig          ", V.summ(V.ic_series(subg, min_n=5)))
# ETF-synchronous region-neutral
print("ETF sync, region-neutral        ", V.summ(V.ic_series(pe, demean_by=V.REGION)))
print("ETF sync, EM/DM-neutral         ", V.summ(V.ic_series(pe, demean_by={c: c in V.EM for c in el.columns})))

print("\n-- check 4: concentration (index) --")
loo = {}
for c in lv.columns:
    loo[c] = V.ic_series(V.signal_panel(lv.drop(columns=c), cap=0.35)).mean()
loo = pd.Series(loo).sort_values()
print("LOO min", loo.index[0], round(loo.iloc[0], 4), " max", loo.index[-1], round(loo.iloc[-1], 4))
print("LOO lowest 5:", loo.head(5).round(4).to_dict())
pu = V.signal_panel(lv.drop(columns=["NASDAQ", "US SmallCap"]), cap=0.35)
print("US collapsed to U.S. only       ", V.summ(V.ic_series(pu)))
pu2 = V.signal_panel(lv.drop(columns=["NASDAQ", "US SmallCap", "U.S."]), cap=0.35)
print("no US buckets at all            ", V.summ(V.ic_series(pu2)))
s = V.ic_series(pi)
print("by year:", s.groupby(s.index.year).mean().round(3).to_dict())
se = V.ic_series(pe)
print("ETF-sync by year:", se.groupby(se.index.year).mean().round(3).to_dict())
# which countries carry it: avg contribution of each country to the IC via signal-rank x return-rank product
pp = pi[(pi.D >= V.LB_START) & (pi.D <= V.LB_END)].dropna(subset=["WR_RES", "fwd"]).copy()
pp["rs"] = pp.groupby("D").WR_RES.rank(pct=True) - .5; pp["rf"] = pp.groupby("D").fwd.rank(pct=True) - .5
contrib = (pp.rs * pp.rf).groupby(pp.country).sum().sort_values()
print("country contribution to rank cov (top/bottom 4):", contrib.tail(4).round(2).to_dict(), contrib.head(4).round(2).to_dict())
print("mean signal pct-rank by country (most persistent):",
      pp.groupby("country").rs.mean().sort_values().round(2).iloc[[0, 1, 2, -3, -2, -1]].to_dict())
