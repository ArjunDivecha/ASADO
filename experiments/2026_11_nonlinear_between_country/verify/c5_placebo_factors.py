#!/usr/bin/env python3
"""c5_placebo_factors.py - verifier checks 5 (circular-shift and permutation nulls) and 6
(overlap with volatility, 20d reversal, 250d momentum, beta to pack, skew) plus portfolio
asymmetry. Inputs:
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_index.pkl
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/verify/panel_etf.pkl
Outputs: stdout only."""
import sys, warnings, numpy as np, pandas as pd
from pathlib import Path
from scipy import stats
warnings.filterwarnings("ignore")
H = Path(__file__).parent; sys.path.insert(0, str(H)); import vlib as V
rng = np.random.default_rng(7)

def lockbox_mats(P, feat="WR_RES"):
    P = P[(P.D >= V.LB_START) & (P.D <= V.LB_END)]
    return P.pivot(index="D", columns="country", values=feat), P.pivot(index="D", columns="country", values="fwd")

def ic_mat(S, F):
    out = []
    for i in range(len(S)):
        m = S.iloc[i].notna().to_numpy() & F.iloc[i].notna().to_numpy()
        if m.sum() >= 20:
            out.append(stats.spearmanr(S.iloc[i].to_numpy()[m], F.iloc[i].to_numpy()[m]).statistic)
    return np.array(out)

for name in ("index", "etf"):
    P = pd.read_pickle(H / f"panel_{name}.pkl")
    S, F = lockbox_mats(P)
    real = ic_mat(S, F); rt = V.nw_t(real)
    print(f"===== {name.upper()}: real IC {real.mean():+.4f} t {rt:.2f}")
    for lo, hi in ((6, 60), (6, 136)):
        sh = []
        for k in range(lo, hi + 1):
            Sk = pd.DataFrame(np.roll(S.to_numpy(), k, axis=0), index=S.index, columns=S.columns)
            sh.append(ic_mat(Sk, F).mean())
        sh = np.array(sh)
        print(f"circular shift k={lo}..{hi}: null mean {sh.mean():+.4f} sd {sh.std():.4f} max {sh.max():+.4f}; "
              f"share >= real {np.mean(sh >= real.mean()):.3f}  z {(real.mean()-sh.mean())/sh.std():.2f}")
    perm = []
    Sv = S.to_numpy()
    for _ in range(2000):
        Sp = Sv.copy()
        for i in range(len(Sp)):
            m = ~np.isnan(Sp[i]); Sp[i, m] = rng.permutation(Sp[i, m])
        perm.append(ic_mat(pd.DataFrame(Sp, index=S.index, columns=S.columns), F).mean())
    perm = np.array(perm)
    print(f"within-date permutation (2000): null sd {perm.std():.4f}; p(one-sided) {np.mean(perm >= real.mean()):.4f}")

    # ---- check 6 ----
    lb = P[(P.D >= V.LB_START) & (P.D <= V.LB_END)].dropna(subset=["WR_RES", "fwd"]).copy()
    for f in ("VOL", "R20", "R20_lag", "R250", "BETA", "SKEW", "RR", "WR"):
        c = lb.groupby("D").apply(lambda g: g.WR_RES.corr(g[f], method="spearman")).mean()
        ic_f = V.ic_series(lb, feat=f).mean()
        def resid(g, cols):
            g = g.dropna(subset=cols)
            X = np.column_stack([np.ones(len(g))] + [stats.rankdata(g[c]) for c in cols])
            y = stats.rankdata(g.WR_RES)
            g = g.copy(); g["res"] = y - X @ np.linalg.lstsq(X, y, rcond=None)[0]; return g
        rr = pd.concat([resid(g, [f]) for _, g in lb.groupby("D")])
        print(f"  {f:<8} corr w/ WR_RES {c:+.3f} | own IC {ic_f:+.4f} | WR_RES ex-{f}: {V.summ(V.ic_series(rr, feat='res'))}")
    allc = ["VOL", "R20", "R250", "BETA", "SKEW"]
    rr = pd.concat([resid(g, allc) for _, g in lb.groupby("D")])
    print(f"  WR_RES ex VOL,R20,R250,BETA,SKEW jointly: {V.summ(V.ic_series(rr, feat='res'))}")
    # portfolio asymmetry
    rows = []
    for D, g in lb.groupby("D"):
        gs = g.sort_values("WR_RES")
        rows.append((gs.fwd.iloc[-7:].mean(), gs.fwd.iloc[:7].mean(), g.fwd.mean(), gs.fwd.iloc[7:-7].mean()))
    b = np.array(rows)
    print(f"  ann. top7-EW {12*(b[:,0]-b[:,2]).mean():+.4f} (t {V.nw_t(b[:,0]-b[:,2]):.2f}); "
          f"bottom7-EW {12*(b[:,1]-b[:,2]).mean():+.4f} (t {V.nw_t(b[:,1]-b[:,2]):.2f}); middle20-EW {12*(b[:,3]-b[:,2]).mean():+.4f}")
    # IC by signal quintile: Spearman within top half / bottom half
    lb["q"] = lb.groupby("D").WR_RES.transform(lambda s: pd.qcut(s.rank(method="first"), 5, labels=False))
    print("  mean fwd excess by signal quintile (ann.):",
          (lb.assign(ex=lb.fwd - lb.groupby("D").fwd.transform("mean")).groupby("q").ex.mean() * 12).round(4).to_dict())
