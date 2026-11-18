#!/usr/bin/env python3
"""
=============================================================================
SCRIPT NAME: experiments/2026_11_nonlinear_between_country/build_backtest_report_inputs.py
=============================================================================

DESCRIPTION:
Writes the three input files the backtest-report skill needs for the
registered "days won" top-7 book: monthly returns of the book and of the
equal-weight benchmark, the book's target weights at each month-end, and the
per-country monthly returns. Covers the design window and the lockbox
together (2001-02 to 2026-10); the report's description says which is which.

INPUT FILES:
- /Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/asado.duckdb
    table t2_levels_daily, variable 'Tot Return Index' (via path_shape.py)

OUTPUT FILES (all under
/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_11_nonlinear_between_country/results/backtest_report_20261117/):
- curves.csv          date, strategy, benchmark   (monthly returns)
- weights.csv         date + one column per country (target weights)
- asset_returns.csv   date + one column per country (return since previous date)
- report_meta.json    title, description and fact strip for the report

VERSION: 1.0   LAST UPDATED: 2026-11-17   AUTHOR: Claude (Fable 5.2) for Arjun Divecha
DEPENDENCIES: pandas, numpy, duckdb, scipy (ASADO venv)
USAGE: venv/bin/python experiments/2026_11_nonlinear_between_country/build_backtest_report_inputs.py
NOTES: gross returns, no costs. Run only after the lockbox has been evaluated.
=============================================================================
"""
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import path_shape as PS
OUT = HERE / "results" / "backtest_report_20261117"; OUT.mkdir(parents=True, exist_ok=True)
p = PS.build(250, "M")
p = p[p["decision_date"] <= "2026-09-30"]
dates = sorted(p["decision_date"].unique())
nxt = {d: n for d, n in zip(dates, dates[1:] + [pd.Timestamp("2026-10-30")])}
countries = sorted(p["country"].unique())
W, R, C = [], [], []
for D, g in p.groupby("decision_date"):
    v = g.dropna(subset=["WR_RES", "fwd_ret"]).sort_values("WR_RES")
    if len(v) < 20:
        continue
    top = v["country"].iloc[-7:]
    w = pd.Series(0.0, index=countries); w[top] = 1 / 7
    W.append(w.rename(D))
    R.append(g.set_index("country")["fwd_ret"].reindex(countries).fillna(0.0).rename(nxt[D]))
    C.append({"date": nxt[D], "strategy": v["fwd_ret"].iloc[-7:].mean(), "benchmark": v["fwd_ret"].mean()})
pd.DataFrame(C).to_csv(OUT / "curves.csv", index=False)
pd.DataFrame(W).rename_axis("date").to_csv(OUT / "weights.csv")
pd.DataFrame(R).rename_axis("date").to_csv(OUT / "asset_returns.csv")
meta = {
 "name": "Days Won: top-7 country book",
 "short_name": "Days won top 7",
 "description": (
  "Each month the book holds, in equal weights, the seven country markets with the highest 'days won' score. "
  "Over the trailing 250 business days the score counts how often a market beat that day's median country return, "
  "and keeps the part of that count which the market's cumulative margin over the median does not explain. "
  "A market that wins most days by a little scores high; one that earned the same margin from a few big days scores low.\n\n"
  "The idea is that steady relative strength is under-noticed and under-priced, while strength that arrives in jumps is "
  "salient and fully priced. The rule was chosen on 2001-2014 and frozen in a committed pre-registration before 2015-2026 was "
  "looked at, so only the period from January 2015 is out of sample. Out of sample the ranking skill held (rank IC +0.044, "
  "t 2.6, the same as in design), but most of the spread came from the bottom seven lagging, not from this top-seven book leading."),
 "universe": "34 T2 country buckets, MSCI-style USD total-return indices",
 "rebalance": "monthly",
 "benchmark_name": "Equal weight, same 34 markets",
 "source": "ASADO t2_levels_daily; experiment 2026_11_nonlinear_between_country (M_20261117_001)",
 "series_type": "returns",
 "notes": ["Design window: return months 2001-02 to 2014-12. Lockbox (out of sample): 2015-01 to 2026-10.",
           "Signal ends one business day before each month-end; returns run month-end to month-end. Gross, index returns."]
}
(OUT / "report_meta.json").write_text(json.dumps(meta, indent=1))
print("wrote", OUT)
