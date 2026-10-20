# Adaptive NN allocation and objective-aligned retraining

Registered design, 2026-10-19, before any new strategy results. User authorized both stages,
past-only tuning, total return selection, and progress updates. The preceding README is
a research review, not results for this study. No production adoption is authorized.

## Mechanism and scope

Forecast gaps may contain information about the relative strength of country opportunities
that a fixed eight-name basket discards. Sparse and dense score-to-weight maps can use this
information without fixed cardinality, and training through those same allocation classes
may better align model learning with compounded portfolio returns. This is a bounded
nested walk-forward comparison, not an architecture hill climb or an unlimited research loop.

Frozen v6d inputs and three original 30-net annual forecast draws come from the completed
cadence study. Copy and hash its panel, factors, trainer, basket engine, predictions, and
archived monthly returns. Use no live database, new data, or additional factor screening.
Known current-vintage/survivor/screening and index-close limitations remain. The history has
already been inspected; chronological historical evaluation is not an untouched holdout.

## Dates, information, and controls

Original forecasts run February 2005-September 2026 (260 months). The first 24 months
initialize forecast calibration. Candidate evaluation histories start February 2007.
Five years of strictly earlier candidate returns initialize tuning. The common primary
evaluation is February 2012-September 2026, 176 months; the last outer period is eight months.
At each February origin, choose parameters using the preceding 60 completed months and
hold them fixed for the next 12 months. Scores and portfolio weights update monthly.
Any monthly calibration/normalization uses only dates strictly before that month.

Controls use the original forecasts: equal eight and strong rank eight, both with the
existing retain-while-rank<=16 rule, continuous holdings from February 2005. Strong weights
are within-held ranks 8..1 divided by36. Validate the full260 monthly returns against the
prior archive before analysis. All comparisons use identical primary dates and eligible
countries. Portfolios are long-only, fully invested, unlevered, with no added position cap.

## Stage 1: existing-forecast allocation

Three maps: softmax, sparsemax, entmax1.5. Temperatures [.25,.5,1,2,4,8]. Two declared
scales: current eligible cross-sectional zero-mean/unit-standard-deviation scores; or
current cross-sectional centered scores divided by the root-mean-square score dispersion
over the preceding up-to60 months. The very first forecast uses its current dispersion
to initialize the trailing-scale calibration history; no prior forecast then exists.
Scale floor1e-8. No ranking-only transformation.

Fourth map: calibrated positive-edge weights proportional to max(a+b*u-h,0), where u is
one of those two score transforms; h in [0,.0025,.005] monthly excess-return units.
Fit intercept and nonnegative OLS slope b on the preceding24-to60 months of genuine
out-of-sample score/realized-excess pairs, with equal total weight per month. Calibration
is updated monthly; hurdle/scale selected annually. If all positive parts are zero, use
equal weights over eligible countries. No cash-timing substitution. Total42 candidates.
Each family's candidate is selected on prior60 compounded portfolio returns; ties within
1e-12 mean log return use lexicographically smallest candidate ID.

## Stage 2: objective-aligned retraining

Same v6d243 inputs, trailing60 completed months, original annual February splits (53 training,
7 validation), GELU256/128, dropout.15, AdamW lr.001/decay.01, batch32, clip5, original
date/draw/member seeds. No architectural, factor, cadence, or optimizer search.

Twelve allocation objectives: softmax/sparsemax/entmax1.5 at temperatures [.5,1,2], plus
positive-part weights max(z-c,0) normalized at c=[0,.5,1], equal-weight fallback if all zero.
All use current eligible cross-sectional standardized network scores z. The positive-part
direct model learns allocation logits, NOT calibrated expected returns: it is the direct
policy counterpart of stage1's calibrated threshold, not a claim of retained calibration.

For each annual origin February2007-February2026, draw0/1000/2000, and member0..29:
1. Train one MSE trajectory, max300 epochs. Track validation mean log portfolio gross
   return separately for all12 maps; keep each map's best checkpoint (improvement1e-7).
   Stop when all12 have30 stale epochs. These12 checkpoints provide matched MSE-trained,
   portfolio-growth-stopped controls without twelve duplicate MSE trajectories.
2. From each map's checkpoint, reset optimizer and fine-tune with that map's direct
   loss = -100*mean_month(log(1+sum_i w_i*r_i)). Fixed lr.0003, same decay/batch/clip,
   max150 epochs, patience20, validation improvement1e-7. Include the initial checkpoint
   in validation selection. No other loss, IR, cost, turnover, or drawdown penalty.
3. Save MSE-control and fine-tuned out-of-sample monthly scores, epochs, seeds, split
   chronology, validation scores and fit status. No incomplete ensembles are accepted.

20 origins*90 members =1800 shared MSE trajectories plus21600 direct fine-tunes =23400
training phases. No refit uses its prediction period's returns. For a candidate, average
raw scores over its90 members, then apply its own map. Do not average portfolio returns
and call it a90-net portfolio. Past-only outer tuning selects among the three parameters
within each family using the candidate's earlier60-month out-of-sample return path.
Both MSE-control and direct-family histories are tuned separately, without future outcomes.

## Selection and reporting

Primary books: four stage1 family policies, four directly retrained family policies, and
one combined policy selecting among all42 stage1+12 direct candidates on prior60 growth.
The two frozen controls are NOT fallbacks in the combined selector. All candidate books
are stateless allocation maps, so switching does not splice incompatible holding states.
Report stage1-only and stage2-only overall selectors, and four matched MSE-growth-stopped
family controls as secondary diagnostics. Total17 reported books including two controls.

Selection objective everywhere: sum(log(1+actual portfolio return)), equivalent to ending
wealth/CAGR on the same interval. Do NOT compound active-return differences. Do not use IR,
turnover, drawdown, volatility, effective holdings, or concentration as selection criteria,
tie-breakers, or gates. Report the latter holding descriptors only to explain allocation.

Repeat complete tuning/evaluation for pooled90, each30-net draw, and each leave-one-draw-out
60-net ensemble (seven cases). Report full primary window, fixed halves (first88/last88),
calendar years and 2020+. Draw/era checks are descriptive return robustness, not hidden
risk objectives. Report full candidate/tuning decisions; no hindsight-best substitution.

Primary18 comparisons: nine primary books versus each of the two controls. Seed20261019,
10000 paired circular12-month block bootstraps of the176 monthly vectors. Recompute CAGR
for every draw. Report ordinary percentile and simultaneous centered/max-studentized
95% difference intervals across18 comparisons. These are conditional on realized strategy
paths, NOT a full bootstrap of training and adaptive selection, and not a search-adjusted
proof of future alpha. Whole pipelines are evaluated chronologically before inference.

## Gates and operations

Gate1: frozen input/source hashes, exact full260 control-return replay, normalization and
allocation math tests. Gate2: complete fits/ensembles, causal calibration/selection,
future-outcome poisoning, independent weights/return/CAGR accounting, and desktop/mobile
report validation. Gate3: historical improvement requires a primary book to have positive
CAGR differences and simultaneous lower95 bounds above zero versus BOTH controls.
Gate4: timestamped forward confirmation required before deployment, not run here.
Historical pass is WATCH maximum; gate3 failure means no demonstrated improvement, not
proof that every candidate is inferior. No production changes or new hardware spending.

Own scratch/cache under Data/work/experiments/nn_adaptive_selection; keepable code and
reports in this experiment directory. Reuse isolated existing Python environment. Benchmark
representative full-member jobs; use measured local CPU worker setup (initial14 one-thread
workers). Exclusive lock, hash-guarded resume, STOP_REQUESTED, quiet window06:00-08:30
America/Los_Angeles. Failed training stops; no silent retry or changed-code cache mixing.
Progress records separate1800 complete member jobs from23400 completed training phases.
Final validation precedes archive hash verification and methodology-ledger verdict.
