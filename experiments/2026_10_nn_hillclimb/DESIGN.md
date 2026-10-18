# Full NN Hill Climb: Proposed Design

Status: DESIGN ONLY, 2026-10-18. No NN search has been registered, implemented,
or started. User requested design while the Timestral covariate trial runs.
This document is a proposal to freeze before execution, not a claim of results.

## Decision

Run a full factorial search of 9,000 configurations of the existing shared
country MLP, with nested chronological selection and increasing ensemble
fidelity. Evaluate all four portfolio buffers for each configuration. Follow
with a bounded local refinement of training mechanics. Keep the existing NN
as the frozen production control. No promotion on a historical winning row.

"Full" means every combination inside the stated core search space, not every
possible neural architecture, optimizer, feature set or trading strategy.
Successive promotion means not every candidate receives a 90-net evaluation;
the eventual claim concerns the whole predefined selection procedure, not an
exhaustive full-fidelity ranking of every candidate.

## Why This Is New

Completed October 7 hill climbs: 11 configurations, 35 splits, 2,450 networks
each; original v1 panel plus a first-half v3 repeat, 4,900 networks total.
Mostly one ingredient at a time, with two heavier combinations. Later tests
covered windows, refit frequency, feature pruning, losses and portfolio rules.
These do not constitute a joint search on the current 234-factor v4 panel.

Hypothesis: architecture, regularization, target loss, stopping criterion and
training-window length interact. A configuration that loses under the old
fixed defaults may improve as part of another combination, but that benefit
must survive selection based on strictly earlier observations and seed draws.
Earlier negative results remain the prior; they are not erased by this search.

## Fixed Data And Control

- Reuse the existing Timestral/NN frozen panel and its exact 234-factor
  `v4_pit_slow_ffill` manifest. No new Bloomberg pulls or live database sessions.
- Same source publication lags and six-month slow-source fill. Clip +/-5,
  zero-impute, and append the same 11 source-presence fractions: 245 inputs.
  No new feature screening, sign flipping, deduplication or source deletion.
- Target: monthly realized country return minus the same-month eligible-country
  equal-weight return. At forecast month D, all fitting labels must be <D.
  X_D is the already shifted/lagged feature row available at origin D.
- Control: `[256,128]`, GELU, dropout .15, AdamW wd .01, lr .001,
  uniform trailing60 months, annual February refit, MSE with soft8 stopping,
  batch32 months, max300 epochs, patience30, gradient clip5, no auxiliary head.
- Three draws at offsets 0/1000/2000, 30 nets each, average 90 raw scores.
  K8 equal weights, retain while rank<=16, no costs or turnover penalties.
- Reproduce saved pooled NN scores and holdings before any search. Existing
  reference: +3.31893147% annual gross active return over 260 months;
  +3.96371792% on the separately initialized fixed34 primary sample.
- Pin actual source files and hashes, not just the repository HEAD. Current
  inspected NN HEAD: `69ebbee8940fd7e05f12f89382c759c1c5c9434d`.

## Core Full Factorial: 9,000 Model Configurations

| Parameter | Values | Count |
|---|---|---:|
| Hidden layers | 64/32; 128/64; 256/128; 512/256; 256/128/64 | 5 |
| Dropout | 0; .15; .30 | 3 |
| AdamW weight decay | 0; .001; .01; .10 | 4 |
| Learning rate | .0003; .001; .003 | 3 |
| Training history cap | 36; 60; 120; 240 months; expanding | 5 |
| Loss family | MSE; Huber(delta=.05); direct soft-top8; MSE then soft-top8; MSE then dual-top8/top16 | 5 |
| Early-stopping score | soft-top8; equal blend of soft-top8 and soft-top16 | 2 |

5 x 3 x 4 x 3 x 5 x 5 x 2 = 9,000. All core configurations use GELU,
presence channels ON, AdamW, batch32, max300 epochs per phase, patience30,
gradient clip5, uniform training weights. The baseline is an exact grid member.
Soft training temperature .5; stopping temperature .25, as in existing code.
Warm-start variants restore the best MSE checkpoint before the portfolio phase;
keep the initial configured LR, reset the stopper for the new phase, and choose
the final checkpoint by the stated stopping score. Record per-phase epochs.
Huber is the explicit piecewise Huber formula with a .05 monthly-return threshold,
not an accidentally substituted soft-top-k objective.

History caps use all available history if less than the cap exists; require at
least 36 prior labeled months. Record effective fit/validation months. This
allows the common early inner folds without silently changing the sample by arm.

For every fitted ensemble, evaluate buffers M={8,12,16,20}, all with K=8.
This creates 36,000 core model/portfolio candidates, not 36,000 independently
trained models. Buffer choice is part of selection from the first stage, so a
good M8/model interaction cannot be discarded by screening only on M16.

## Chronological Evaluation

Primary: fixed34, September2014 through September2026, 145 monthly returns,
matching the ongoing Timestral comparison. Use 13 annual February outer
cutoffs, 2014-02 through 2026-02. The first primary months use the model chosen
at February2014, not a model selected using the rest of 2014.

At outer origin O:
1. Inner stage A forecasts the latest three complete February-to-January
   years strictly before O, 36 months total.
2. Later inner stages use the latest five complete years before O, 60 months.
3. Each inner forecast comes from a model trained only on labels preceding
   that INNER forecast's refit origin, with its own past-only stopping set.
4. Choose hyperparameters and buffer using only these inner OOS observations.
5. Refit the chosen model on observations available before O. Average90 nets.
   Hold the configuration fixed until the following February, scoring each
   month's then-available X_D. Never use an outer-year return in its own choice.

Inner stopping sets preserve the current baseline rule: randomly select 12%
of each fold's historical training months (minimum3), separately per draw.
These random historical stopping months are not the hyperparameter test folds;
the latter are strictly chronological. Match draw/seed/validation identities
across configurations, never include a later label at any layer.

Cache by data/code/configuration hashes, exact training/stopping indices,
refit origin and seed. The same inner fold can be reused by several outer
years. Cached future results must be inaccessible to a given outer selector.
A poison test must demonstrate this, not merely a date assertion.

The primary selected book starts empty at September2014 and carries its OWN
holdings across annual hyperparameter and buffer changes. No splicing returns
from separately initialized candidate books. Replay the frozen baseline from
the identical initial date/state. Supplement the full 260 months separately;
early years with insufficient inner history retain baseline until five complete
annual inner forecast years exist. Do not manufacture a full260-month nested
search history when the required history is unavailable.

## Fidelity And Promotion

| Stage | Candidates | Inner OOS years | Nets per fold | Purpose |
|---|---:|---:|---:|---|
| 0 | Baseline plus fixed timing probes | Small frozen subset | Up to30 | Reproduction, leakage tests, measured runtime |
| A | All9,000 | Latest3 | 3, one per draw | Exhaustive low-fidelity joint screen |
| B | 96 model configs | Latest5 | 10, balanced across draws | Reduce seed noise and short-window winners |
| C | Up to9 incl. baseline | Latest5 | 90, 30 per draw | Final high-fidelity ranking |
| Outer | Selected config/buffer + frozen control | Following outer year | 90 | Honest causal replay of the selector |

Primary inner objective is mean monthly GROSS active return of the K8
buffered portfolio, not in-sample loss, isolated rank IC, IR or turnover.
Each model is ranked by its best buffer, with every tried buffer accounted for.
Stage B promotion: force baseline, best model for each architecture and loss
family, then fill to96 unique configurations by objective. Stage C: top8
unique models plus baseline if absent, maximum9. Fixed candidate ID resolves
exact ties; fixed buffer order 16,12,20,8 resolves buffer ties.

No second-stage cuts based on outer results, calendar-era stories, draw cherry
picking or "just one more" parameter. Preserve failed jobs and promotions.
Numerical failures are reported as failed candidates, never successful fallbacks.
Systemic failures block the affected stage. A replacement requires an audit trail.

## Bounded Local Refinement

After C, for that outer year's best model and baseline, try the following
single-coordinate neighbors on the SAME earlier five-year inner window.
Deduplicate identical configurations before fitting. Evaluate90 nets per fold;
do not search all their new combinations or recursively expand neighbors.

- Activation: replace GELU with ReLU or SiLU.
- Normalization: add LayerNorm before each activation (no BatchNorm across countries/months).
- Batch months: 8,16,64 instead of32.
- Stopping patience: 15 or60; keep max300 epochs per phase.
- Gradient clip: 1 instead of5.
- Source-presence channels: OFF (all234 factors remain).
- For soft-loss arms only: training temperature .25 or1 instead of.5.
- For Huber only: threshold .025 or.10 instead of.05.

At most12 distinct new neighbors per anchor (24 per outer fold); conditional
tau/Huber options are mutually exclusive. Each neighbor changes ONE coordinate;
this is a bounded local refinement around an exhaustive joint core, not an
exhaustive search of optimizer/activation/normalization interactions. Re-evaluate
both anchors and all applicable neighbors with the same complete seeds.

Choose between core finalist and refined neighbors using only inner returns.
If the top candidate's paired block-bootstrap lower95% bound versus the
90-net baseline is not positive, retain the baseline for that outer fold.
Use 2,000 common circular12-month block resamples, seed20261018. This inner
fallback is a predeclared stability rule, NOT a statistical discovery claim.
Freeze it before running; do not add/remove it after seeing selector performance.

## Not In This Search

No new instruments or country-universe search; matching the NN is a deliberate
choice, not an instrument restriction. No new factors or data-source pruning,
news vetoes, auxiliary prediction heads, residual-target forecasts, volatility-
scaled targets, attention/Transformer replacement, Fuzzy blends, leverage or
exposure dials. Prior tests already examined many of these mechanisms.
No changing K in the primary book: that changes diversification/risk as well as
the model. No recency-weight search or production refit-month search.

Refit frequency is a separately labelled diagnostic on the core winner only:
annual12 versus6/3/1-month weight refits, using past-only selected settings.
Compare each to the baseline at the SAME refit cadence, carry holdings, and
do not pick a frequency using the primary outer outcomes. This is not a
second adopted winner or part of the primary improvement claim.
Cap these diagnostics at42,120 extra net fits: 13 annual folds x(2+4+12)
refits/year x90 nets x2 books (selected model and matched-cadence baseline),
an upper bound including final partial years. Never train on unlabeled future
months merely to fill that bound. Annual12 results are already cached.

## Evidence And Gates

Headline = the continuous nested-selector-minus-frozen-NN paired return on
the same145 months. Also show its fallback fraction and actual chosen settings.
Separately show any best fixed full-sample configuration as HINDSIGHT; never
substitute that curve for the selector. Do not claim a full-fidelity9,000-row
leaderboard if only the promoted configurations received90 nets.

Report gross annual active return, CAGR, NW t/interval (six monthly lags),
10,000-rep circular12-month-block bootstrap, rank IC, IR, initial-wealth-aware
drawdowns, seed/draw variability, turnover as a diagnostic, full-year/era
performance, holdings, chosen configurations, stage survival and runtime.
Show comparison with the completed Timestral covariate arm on identical dates,
but do not change the NN selector objective to beat whichever challenger wins.

Gate1: frozen provenance, original baseline reproduction and training-loop tests.
Gate2: deterministic selection, no future access at any layer, carried-holdings
accounting, complete candidate/failure/search ledger and numerical validation.
Gate3: primary paired improvement >=0.50 percentage points/year, NW t>=2,
positive lower95% block-bootstrap bound, positive majority of complete calendar
years (at least6 of11); at least2 of3 matched30-net draw comparisons positive,
and the paired mean remains positive after removing any one draw and replaying
the remaining60-net candidate/control books. The .50-point floor is a material-
improvement threshold, not a transaction-cost charge. Preserve diagnostics if it fails.
Gate4: forward timestamped paper-book validation with frozen algorithm before
any production adoption. Historical passing is WATCH at most, never promotion.

Search accounting includes all9,000 core configurations x4 buffers plus every
applicable local neighbor and diagnostic. Preserve exact counts per outer year,
including discarded candidates and repeats; repetitions are not independent
new strategies. Use a LOW-FIDELITY selector placebo diagnostic: all9,000 core
models at3 nets on every annual origin2009-02 through2026-02 (18 origins).
This adds at most81,000 fits for the three origins not in stage A's cache.
Rerun a separate coarse-only annual selector under50 within-month country-return
permutations, RNG seed20261018. All models and the frozen NN control are scored
against the SAME permuted target panel in a replication; country identities,
holding continuity and the cross-sectional benchmark remain fixed.
There are no B/C promotions or local refinements in this coarse surrogate.
It tests search/portfolio machinery, NOT the final high-fidelity selector or a
retrained end-to-end neural null. Rerunning full promotions on cached scores
would be invalid: different null winners lack the required10/90-net fits.
No multiplicity claim
from a bootstrap that conditions on the observed shortlist; no fake full-grid
max-t correction when most grid members lack full-fidelity outer series.

All historical returns have already been viewed in earlier experiments. The
234-factor screen itself used historical outcomes, and inputs are not fully
vintage-safe. Nested chronological replay prevents mechanical selection leakage,
but cannot recreate an untouched historical holdout or erase researcher's prior
knowledge. Future performance is the genuine new validation sample.

Execution convention: monthly index close-to-close, one-month holdings, no
extra delay beyond the forecast-origin boundary. Not next-open ETF fills.
Any gross portfolio Sharpe>1.5 triggers delayed-signal/hold diagnostics before
reporting. All research gross; never add transaction-cost/turnover gates.

## Runtime, Isolation And Deliverables

Do not promise a wall time from the old small one-at-a-time search. One current
660-net baseline draw took37.6s wall with14 workers, mean .4s/net, but wider,
longer-window, two-phase and soft-objective models differ materially.

For the primary13 outer cutoffs, stage A's rolling three-year windows share
15 distinct annual inner origins: 9,000 x15 x3 =405,000 unique core screen
fits, not13 copies of every screen. Conservative additive upper bounds before
further cache reuse: B=62,400; C=52,650; local refinement<=140,400;
outer chosen refits=1,170. Total<=661,620 net fits, excluding the tiny pilot,
control reproduction and the separately budgeted refit-cadence diagnostics.
Extra nets must NOT be quietly added as failed candidates are retried.

Stage0 timing probes: ten fixed profiles (baseline, widest, deepest, short
window, expanding, direct-soft, warm-soft, warm-dual, Huber, LayerNorm), three
fixed origins (2011-02,2018-02,2026-02), one net from each of the three draws.
Repeat the same90 jobs at4/8/14 workers: at most270 timing fits. No portfolio scoring
used to alter the design. Publish measured projected CPU-hours, memory/disk
and a capped job manifest before execution. This is potentially an overnight
or multi-day CPU job, not a promised few-minute run. If the available budget
cannot finish it, mark incomplete or obtain an explicitly revised design;
do not silently shrink the grid and call it full.

Exact baseline reproduction is separately capped at22 historical folds x90
nets=1,980 fits, including the full260-month score replay. Total conservative
job ceiling including core, local refinement, cadence diagnostics, baseline
reproduction, timing and the coarse placebo cache =786,990 fits before further
cache reuse. Cap300
epochs per phase (600 total for two-phase arms); all failed/aborted fits count
against the job budget, and infrastructure retries are recorded separately.

All-baseline fallback is a valid outcome, not a numerical error or a win:
report a zero paired gap, a degenerate bootstrap interval and undefined NW t
when paired variance is zero. The improvement gate then fails. Test this case.

Use a dedicated worktree and experiment venv, copy/freeze the NN source and
inputs, keep all output under ASADO's own experiment/scratch directories.
CPU process pool with one BLAS/Torch thread per worker, initially benchmark
4/8/14 workers; choose throughput without contention with production jobs.
Do not start the CPU sweep while Timestral inference is occupying this host.
No paid compute or package changes to either production environment.
No code, calendar, weights, config or service changes in live T2 NN/Fuzzy/ASADO.

Implementation tests must catch a specific current API trap: generic train_one
treats every non-MSE loss as soft-top8 unless explicitly dispatched. Do not
pass a Huber string and assume Huber ran. Use explicit enum validation and
known-answer loss/gradient tests, reuse the existing issue5 Huber/dual formulas,
and assert unknown objectives fail closed. Verify the current baseline path
still reproduces its exact weights/scores before extending the isolated driver.

Required outputs: frozen grid/job manifests and hashes; independent unit and
future-poison tests; per-stage results and complete promotion/failure records;
cached OOS predictions; per-draw/pooled comparisons; continuous holdings; paired
stats; selected-parameter path; HTML report with seed/era/selection diagnostics;
methodology registration/verdict and dated RESULTS.md/lesson. Main remains
unchanged and the incumbent stays in production unless separately approved.

## Before Execution

1. Review/freeze this design and exact source/data hashes.
2. Register a NEW methodology experiment and all search counts before outcomes.
3. Implement and test in its dedicated worktree; do not reuse the old random-CV
   hill-climb as though it were a nested chronological selector.
4. Reproduce the incumbent, benchmark resources, then run the frozen job manifest.
5. Report the selector before hindsight winners. Retain the incumbent on failure.

References inspected: T2 NN rank_model/README.md steps7/11/12/16 and current
issue2/3/5 results; hillclimb_nn.py, walk_forward.py, train_nn.py, and the
current v4 draw summary. Exact baseline hashes are already available in the
Timestral full209 frozen manifest; they must be rechecked at execution.
