#!/usr/bin/env python3
"""c7_extra.py - verifier check 5 (clean circular-shift null, no wrap into windows that
contain the target month) and check 7 (stale-data runs, year exclusions, mean-vs-median pack,
weekly-block returns, min-traded-days). Inputs: vlib.py DuckDBs (read-only) and
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_index.pkl
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_etf.pkl
Outputs: stdout only."""
import sys, warnings, numpy as np, pandas as pd
from pathlib import Path
from scipy import stats
warnings.filterwarnings("ignore")
H = Path(__file__).parent; sys.path.insert(0, str(H)); import vlib as V
for name in ("index", "etf"):
    P = pd.read_pickle(H / f"panel_{name}.pkl"); P = P[(P.D >= V.LB_START) & (P.D <= V.LB_END)]
    S = P.pivot(index="D", columns="country", values="WR_RES"); F = P.pivot(index="D", columns="country", values="fwd")
    def icm(Sx):
        o = []
        for i in range(len(Sx)):
            m = ~np.isnan(Sx[i]) & F.iloc[i].notna().to_numpy()
            if m.sum() >= 20: o.append(stats.spearmanr(Sx[i][m], F.iloc[i].to_numpy()[m]).statistic)
        return np.mean(o)
    T = len(S); real = icm(S.to_numpy())
    sh = {k: icm(np.roll(S.to_numpy(), k, axis=0)) for k in range(1, T)}
    sh = pd.Series(sh)
    clean = sh[(sh.index >= 6) & (sh.index <= T - 13)]
    print(f"{name}: real {real:+.4f}; clean shifts k=6..{T-13}: mean {clean.mean():+.4f} sd {clean.std():.4f} "
          f"max {clean.max():+.4f} (k={clean.idxmax()}); share>=real {np.mean(clean >= real):.3f}; "
          f"z vs null {(real - clean.mean())/clean.std():.2f}")
    print(f"   lookahead shifts k={T-12}..{T-1} (future signals): mean {sh[sh.index >= T-12].mean():+.4f}; k=1..5 mean {sh[sh.index<=5].mean():+.4f}")
    s = V.ic_series(P)
    for ex in ([2020], [2026], [2020, 2026], [2019, 2020]):
        k = s[~s.index.year.isin(ex)]
        print(f"   ex {ex}: IC {k.mean():+.4f} t {V.nw_t(k.values):.2f}")
lv = V.index_levels()
# stale runs in lockbox (consecutive zero-change business days)
z = (np.log(lv.ffill(limit=5)).diff() == 0) | lv.isna()
z = z[(z.index >= "2013-12-01") & (z.index <= "2026-10-31")]
runs = {c: int(z[c].astype(int).groupby((~z[c]).cumsum()).sum().max()) for c in lv.columns}
print("longest zero/NaN run (bdays) 2013-12..2026-10, top 6:", dict(sorted(runs.items(), key=lambda x: -x[1])[:6]))
print("zero-return share by country, top 5:", z.mean().sort_values().tail(5).round(3).to_dict())
# last real change date per country before 2026-10-31
lr = np.log(lv).diff(); lastchg = {c: str(lr[c][(lr[c] != 0) & lr[c].notna() & (lr.index <= "2026-10-31")].index.max().date()) for c in lv.columns}
print("countries whose last change is before 2026-10-29:", {c: d for c, d in lastchg.items() if d < "2026-10-29"})
# min traded days and weekly-block version
for mf in (0.6, 0.9, 0.95):
    print(f"min traded frac {mf}: ", V.summ(V.ic_series(V.signal_panel(lv, cap=0.35, min_frac=mf))))
# weekly (every 5th bday) sampled levels -> 5-day returns; N=50 blocks, lag 1 block
wk = lv.ffill(limit=5).iloc[::-1].iloc[::5].iloc[::-1]
print("index, 5-day-block returns, N=50 blocks:", V.summ(V.ic_series(V.signal_panel(wk, N=50, lag=1, cap=0.7, fwd_levels=lv))))
el = V.etf_levels()
wke = el.ffill(limit=5).iloc[::-1].iloc[::5].iloc[::-1]
print("etf,   5-day-block returns, N=50 blocks:", V.summ(V.ic_series(V.signal_panel(wke, N=50, lag=1, cap=0.7, fwd_levels=el))))
