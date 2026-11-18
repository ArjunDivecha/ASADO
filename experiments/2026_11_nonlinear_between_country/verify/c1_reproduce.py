#!/usr/bin/env python3
"""c1_reproduce.py - verifier check 1 + 2: independent reproduction of the lockbox IC,
and embargo / forward-skip sensitivity. Inputs: see vlib.py (read-only DuckDBs).
Outputs: stdout only, plus panel pickle in the verify dir:
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_index.pkl"""
import sys, numpy as np, pandas as pd
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); import vlib as V
lv = V.index_levels()
p = V.signal_panel(lv, cap=0.35, extra=True)
p.to_pickle(Path(__file__).parent / "panel_index.pkl")
s = V.ic_series(p); print("repro cap0.35        ", V.summ(s), s.index[0].date(), s.index[-1].date())
print("repro EM/DM neutral  ", V.summ(V.ic_series(p, demean_by={c: c in V.EM for c in lv.columns})))
print("repro no cap         ", V.summ(V.ic_series(V.signal_panel(lv, cap=None))))
# compare with existing panel
old = pd.read_parquet(Path(__file__).parent.parent / "results/pathshape_panel_N250_M.parquet")
m = p.merge(old, left_on=["D", "country"], right_on=["decision_date", "country"], suffixes=("", "_old"))
m = m[(m.D >= V.LB_START) & (m.D <= V.LB_END)]
print("rows matched", len(m), " max|WR_RES diff|", np.nanmax(np.abs(m.WR_RES - m.WR_RES_old)),
      " max|fwd diff|", np.nanmax(np.abs(m.fwd - m.fwd_ret)), " NaN-pattern mismatch",
      int((m.WR_RES.isna() != m.WR_RES_old.isna()).sum()))
print("\n-- check 2: embargo lag (business days before D) --")
for lag in (0, 1, 2, 5, 10, 21, 42, 63):
    print(f"lag {lag:>2}  ", V.summ(V.ic_series(V.signal_panel(lv, cap=0.35, lag=lag))))
print("\n-- forward return starting k bdays after D --")
for k in (1, 2, 5):
    print(f"fwd_skip {k} ", V.summ(V.ic_series(V.signal_panel(lv, cap=0.35, fwd_skip=k))))
print("\n-- window N --")
for N in (60, 120, 180, 250, 375, 500):
    print(f"N {N:>3}    ", V.summ(V.ic_series(V.signal_panel(lv, N=N, cap=0.35))))
print("\n-- design window, same code --")
print("design   ", V.summ(V.ic_series(p, start=pd.Timestamp("2001-01-31"), end=pd.Timestamp("2014-11-30"))))
