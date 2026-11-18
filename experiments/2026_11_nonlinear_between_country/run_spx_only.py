#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/run_spx_only.py
=============================================================================

DESCRIPTION:
Owner-requested variant (2026-11-17) of the "days won" country signal: the
United States appears ONCE, as the S&P 500 bucket ("U.S."). The NASDAQ and
US SmallCap buckets are removed from the universe, so they no longer sit in
the daily cross-country median that every market is scored against, and can
no longer be held. Everything else is the registered recipe: 250 business
days, one-business-day embargo, days won against the daily median, residual
to the cumulative margin, equal-weight top 7, monthly.

Runs the whole history (return months 2001-02 to 2026-10) and writes the
inputs for the standard backtest report. NOT a pre-registered test: the
lockbox had already been seen when this variant was specified, so its
numbers are descriptive.

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily, variable 'Tot Return Index'
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/loop/asado_loop.duckdb
    tables etf_total_return_daily, etf_t2_map (ETF-marked check only)

OUTPUT FILES (under
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/backtest_report_spx_only_20261117/):
- curves.csv, weights.csv, asset_returns.csv, report_meta.json
- summary.json   rank IC, book and bottom-book statistics by window

VERSION: 1.0   LAST UPDATED: 2026-11-17   AUTHOR: Claude (Fable 5.2) for Arjun Divecha
DEPENDENCIES: duckdb, pandas, numpy, scipy (ASADO venv)
USAGE: venv/bin/python experiments/2026_11_nonlinear_between_country/run_spx_only.py
NOTES: gross returns, no cost or turnover penalty.
=============================================================================
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_and_eval as B, path_shape as PS, lockbox_report as LR
DROP = ["NASDAQ", "US SmallCap"]
_orig = PS.load_tr
PS.load_tr = lambda: _orig().drop(columns=DROP)
OUT = HERE / "results" / "backtest_report_spx_only_20261117"; OUT.mkdir(parents=True, exist_ok=True)
p = PS.build(250, "M")
p = p[p["decision_date"] <= "2026-09-30"]
etf = LR.etf_forward(LR.month_ends())
p = p.merge(etf, on=["decision_date", "country"], how="left")
WIN = {"full_2001_2026": ("2001-01-01", "2026-09-30"), "design_2001_2014": ("2001-01-01", "2014-11-30"),
       "after_2015": ("2014-12-01", "2026-09-30")}
summ = {"universe": int(p["country"].nunique()), "dropped": DROP}
for k, (s, e) in WIN.items():
    q = p[(p.decision_date >= s) & (p.decision_date <= e)]
    b = LR.book(q, "WR_RES", "fwd_ret")
    cagr = lambda r: float((1 + r).prod() ** (12 / len(r)) - 1)
    summ[k] = {"ic": LR.ic_stats(q, "WR_RES"), "ic_em_dm_neutral": LR.ic_stats(q, "WR_RES", neutral=True),
               "book_index": LR.book_stats(b), "book_etf": LR.book_stats(LR.book(q, "WR_RES", "etf_fwd")),
               "bottom_minus_ew_ann": round(float((b["bottom"] - b["ew"]).mean() * 12), 4),
               "bottom_minus_ew_nw_t": round(B.nw_t((b["bottom"] - b["ew"]).to_numpy(), 3), 2),
               "ew_ex_bottom7_cagr": None}
    # equal weight of everything except the bottom 7
    rows = []
    for D, g in q.groupby("decision_date"):
        v = g.dropna(subset=["WR_RES", "fwd_ret"]).sort_values("WR_RES")
        if len(v) >= 20: rows.append(v["fwd_ret"].iloc[7:].mean())
    summ[k]["ew_ex_bottom7_cagr"] = round(cagr(pd.Series(rows)), 4)
(OUT / "summary.json").write_text(json.dumps(summ, indent=1))
dates = sorted(p["decision_date"].unique()); nxt = dict(zip(dates, dates[1:] + [pd.Timestamp("2026-10-30")]))
countries = sorted(p["country"].unique()); W, R, C = [], [], []
for D, g in p.groupby("decision_date"):
    v = g.dropna(subset=["WR_RES", "fwd_ret"]).sort_values("WR_RES")
    if len(v) < 20: continue
    w = pd.Series(0.0, index=countries); w[v["country"].iloc[-7:]] = 1 / 7
    W.append(w.rename(D)); R.append(g.set_index("country")["fwd_ret"].reindex(countries).fillna(0.0).rename(nxt[D]))
    C.append({"date": nxt[D], "strategy": v["fwd_ret"].iloc[-7:].mean(), "benchmark": v["fwd_ret"].mean()})
pd.DataFrame(C).to_csv(OUT / "curves.csv", index=False)
pd.DataFrame(W).rename_axis("date").to_csv(OUT / "weights.csv")
pd.DataFrame(R).rename_axis("date").to_csv(OUT / "asset_returns.csv")
meta = {"name": "Days Won: top-7 country book, one US market (S&P 500)", "short_name": "Days won top 7",
 "description": (
  "Each month the book holds, in equal weights, the seven country markets with the highest 'days won' score, out of 32 markets. "
  "The United States appears once, as the S&P 500; the NASDAQ and US small-cap buckets are removed, so three overlapping US "
  "series no longer shape the daily median every market is scored against. Over the trailing 250 business days the score counts "
  "how often a market beat that day's median country return, and keeps the part of that count its cumulative margin over the "
  "median does not explain. Steady winners score high; markets that earned the same margin from a few big days score low.\n\n"
  "The 250-day recipe was chosen on 2001-2014 and frozen before 2015-2026 was examined, but this one-US-market version was "
  "specified afterwards at the owner's request, so no part of this run is a clean out-of-sample test. Read it as a description "
  "of how the rule behaves with the US counted once."),
 "universe": "32 markets: T2 country buckets with one US market (S&P 500)", "rebalance": "monthly",
 "benchmark_name": "Equal weight, same 32 markets",
 "source": "ASADO t2_levels_daily; experiment 2026_11_nonlinear_between_country, run_spx_only.py",
 "series_type": "returns",
 "notes": ["Signal ends one business day before each month-end; returns run month-end to month-end. Gross, index returns.",
           "Rule chosen on 2001-2014. The one-US-market variant was specified after 2015-2026 had been seen."]}
(OUT / "report_meta.json").write_text(json.dumps(meta, indent=1))
print(json.dumps(summ, indent=1))
