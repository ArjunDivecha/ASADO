# Full Timestral-209M Hill-Climbing Suite

Registered `M_20261018_003` on 2026-10-18 before grid computation.
User-authorized continuation after the separate fixed 123M and 209M trials.

## Completed Result

No improvement on the registered primary gross-active-return metric. On the
fixed-34 primary sample: annual walk-forward selector +0.18%/year, original
209M +1.62%, NN +3.96%. Even the best fixed configuration selected over the
entire primary sample was only +3.58%; zero of 960 configurations beat NN on
this metric. The winner's CAGR (10.51%) was almost the same as NN's (10.49%),
so this is not a claim that no secondary metric ever improved.

Primary selector minus NN: -3.79 percentage points/year, NW t=-1.61,
95% 12-month-block-bootstrap interval [-8.37,+0.56]. Failed improvement gate 4;
the observed shortfall is not statistically decisive. Winner's familywise
max-t p=0.942. The longer-history supplemental selector also lagged NN,
+2.00% versus +3.72%/year on 2010-02 through 2026-09.

Hindsight winner: 240-month context, joint variates, 12-month causal volatility
scaling, symmetric averaging, central q10..q90 mean score, K8/M16. This is a
searched result, not an adopted strategy. Annual parameter selection did not
preserve its apparent benefit.

All 60 inference settings and 960 portfolios completed; 165 numerical/inference
checks and 3 actual browser checks passed. Inference took about 18.2 minutes.
Open `results/report.html` for the full interactive leaderboard and parameter path.

960 configurations: 5 contexts x 2 groupings x 3 return scales x symmetry on/off
x 4 quantile ranking scores x 4 buffer thresholds. All use the full float32
209,312,256-parameter checkpoint; eight equal-weight holdings. No training,
covariates, security-universe search, paid inference, or production promotion.

Primary evaluation: fixed 34 countries, September 2014 to September 2026,
145 months. Each September selects settings using only the preceding 60 months.
The chosen portfolio carries holdings through parameter switches. The full-
sample best fixed configuration is separately labelled hindsight-selected.

Read `results/RESULTS.md`, `summary.json`, or the standalone `report.html` after
completion. The full 960-row leaderboard, annual parameter path, selected
holdings, monthly returns, validation and provenance are retained beside it.

Isolated source code on branch `codex/timestral-zero-shot-20261018`:
`Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_timestral/`.

Run `hill_tests.py`, `hill_infer.py`, `hill_evaluate.py`, then after browser
verification `hill_archive.py`, using that experiment's `.venv/bin/python`.
`hill_infer.py` resumes only matching specification/configuration/hash artifacts.
CPU: two worker processes, four threads each. Frozen corpus and model are reused
read-only from `Data/work/experiments/timestral_zero_shot_209/`.
All new scratch output is `Data/work/experiments/timestral_hillclimb_209/`.

This is exploratory: earlier historical aggregate results have already been
viewed, pretrained financial-data overlap is unknown, the country universe is
survivor-selected, and revised monthly index returns are research marks rather
than next-open ETF fills. A searched historical winner is not production alpha.
