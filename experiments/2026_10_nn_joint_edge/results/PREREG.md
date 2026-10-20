# Joint 90-Net Calibrated-Edge Portfolio Training

2026-10-19. Frozen before new strategy outcomes. Research only; no production change.

## Hypothesis And Prior

Training the pooled ensemble on the portfolio actually held may improve capital
allocation because member-level forecast losses ignore calibration, normalization,
and the retained basket through which forecasts become invested country weights.
M_20261019_003 did not train this mechanism: its networks optimized individual,
fresh, uncalibrated allocations. That negative result remains the prior to beat.
The hypothesis/methodology ledgers, experiment results, local graveyard and external
Investment Learnings were checked. No settled test of this mechanism was found.

## Data And Timeline

Reuse only the frozen 232-factor + 11-source-indicator panel and canonical member-
normalized forecasts from M_20261019_003 and its registered ancestors. No live DB,
new Bloomberg calls, new factors, production writes or paid compute. Existing
factor-selection, current-vintage, universe/survivorship and research-reuse caveats
remain: this is a historical walk-forward comparison, not a new untouched holdout.

Outer origins: February 2012 through February 2026, annual; final period ends
September 2026. Common evaluation: 176 months. At each origin, the preceding 60
months split CHRONOLOGICALLY into 48 training and 12 validation months. No outer
return enters fitting or selection. An annual forecast is produced by a model
fixed at that origin; calibration updates monthly using only earlier outcomes.
Do not refit on validation after choosing a checkpoint. Earlier validation outcomes
can enter later-month calibration only when already realized. Three independently
initialized FULL 90-net repetitions, not three separately optimized 30-net blocks.
Repetition zero is primary; all three must be reported without choosing the best.

## Exact Portfolio

Normalize each member's eligible cross-section, average all 90 members, then
center the pooled score q. Cross scale divides by its current cross-sectional
standard deviation; trailing scale divides by RMS of up to 60 prior pooled-score
dispersions. Preserve all eligibility masks. Monthly nonnegative-slope OLS maps
transformed scores to excess returns using 24-60 prior OOF months, equal weight
per month. Score/label pairs must be strictly earlier than the decision month.
Six configurations: cross/trailing scale x hurdles 0, .0025, .005 monthly decimal.
Edge = max(intercept + slope * transformed_score - hurdle, 0).

Keep eight admissible names: retain prior members while their pooled-score rank
is at most sixteen; fill vacancies in descending pooled-score order. Stable ties
use frozen country order. This is a basket of eight even if fewer receive positive
edge weights. Normalize positive edges within the basket; all-zero fallback is
equal weight WITHIN the eight-name basket. Fully invested, long-only, no cash,
leverage, risk, turnover, drawdown or cost objective. Growth is log(1 + sum(w*R)),
where R is the simple country return, never mean country log returns.

## Causal State Replay And Its Limits

Training a new model does not create historical OOF forecasts. For each past
decision month, calibration coefficients and trailing dispersion are therefore
replayed from the policy's LOGGED genuine OOF forecast history as known then,
not fitted to the candidate's in-sample predictions. Before first deployment use
canonical OOF history beginning February 2005; thereafter append the policy's
actual selected OOF forecasts. Joint and MSE-control policies own separate histories.
For each candidate forward pass, recompute the exact hard retained-basket path
through all 60 past months, beginning with the actual policy basket immediately
before that interval. Training loss uses only its first 48 months; validation uses
only its last 12. All historical calibration states used in each training loss
precede the relevant training month. Outer deployment carries its ACTUAL basket
across refits/configuration changes; it never adopts an inner counterfactual basket.

This is exact portfolio evaluation CONDITIONAL on logged causal calibration state,
not differentiation through prior fitting decisions or counterfactual calibration
histories. Hard ranking/retention is piecewise constant: autograd differentiates
the actual continuous edge weights inside each rank cell; basket membership is
recomputed every step, with no straight-through or softened-top-k surrogate.
Rank-boundary derivatives are unavailable. This is local nonsmooth optimization,
not proof of a global optimum or exact differentiation through discrete decisions.

## Fitting And Selection

Each ensemble has 90 GELU MLPs: 243 -> 256 -> 128 -> 1, dropout .15 during MSE
warm-up. Seeds: 20261019 + repetition*1000000 + origin_index*10000 + member.
Joint all-member MSE warm-up: AdamW lr .001, weight decay .01, full 48-month
batch, max 120 epochs, patience 20 on mean member validation MSE, improvement
threshold 1e-9, gradient norm cap 5. Restore one global ensemble checkpoint. Same warm-up for every
configuration and for the MSE-only control. MSE loss sums per-member monthly-
averaged MSE, so no member is preferentially weighted.

From that common state, jointly fine-tune ALL 90 nets for each of six configurations:
AdamW lr .00003, weight decay .01, max 60 epochs, patience 12, gradient norm cap 5;
loss = -100 * mean training monthly log portfolio growth. Full chronological batch,
dropout disabled for the exact deployed-ensemble forward. Validation checkpoint
selection maximizes compounded growth over the 12 historical validation months,
including epoch zero (no fine-tuning). Improvement threshold 1e-7; ties retain
earlier epoch. Select configuration by greatest validation log growth, ties within
1e-12 resolved lexicographically. MSE-only control selects among the same six
configurations from the SAME warm-up without portfolio fine-tuning, using its own
causal history. No selection across the three repetitions.

Compute design/epoch caps are fixed before benchmark. CPU thread count is chosen
only by synthetic representative full-90 forward/backward timing, never by returns.
Use the existing isolated environment. Honor STOP_REQUESTED and pause training
06:00-08:30 America/Los_Angeles. Exclusive lock, immutable source/data hashes,
atomic per-origin caches; never mix revised training code with completed caches.
45 outer ensemble fits, 270 joint candidate fits maximum; 4050 MSE member
trajectories (45 simultaneous 90-member warm-ups), not 270 individual-net fits.

## Comparisons And Gates

Report total compounded gross return first, CAGR only as its annualized equivalent.
Comparators over IDENTICAL 176 months: original frozen NN retained equal eight and
strong-rank eight; M003 member-normalized retained equal eight/strong eight and
calibrated-edge selector; and each repetition's matched MSE-only calibrated-edge
control. Also report annual returns, choices, actual weights, funded/effective
names, accepted epoch counts and all three seeds. Do not promote a hindsight
best configuration, checkpoint or repetition as the result.

Gate 1: hashes, masks, normalization invariance, Torch/independent-NumPy portfolio
agreement, finite-difference local gradients, retention/fallback, strict past-only
calibration and future-label canaries, deterministic replay, all fit accounting.
Gate 2: complete matched 176-month OOF paths in all three repetitions; no failed
or omitted fits, independent return/weight/state/choice reconstruction.
Gate 3: primary joint total return exceeds BOTH original existing NN retained
controls AND its matched MSE-only control, with positive primary improvement over
matched MSE in at least two of three repetitions. In addition require simultaneous
95% lower log-growth-difference confidence bounds >0 for the three primary contrasts
(10000 circular 12-month block resamples, seed 20261020, max absolute studentized
deviation across contrasts). This is conditional historical evidence, not a full
bootstrap of model reselection; no risk metrics enter choice or gate.
If Gate 3 fails: DEAD for this registered upgrade, not proof all joint training
fails. Historical success is WATCH at most; no forward timestamped test or
production adoption is authorized. Archive validated report/results and readback
hashes, record methodology verdict through the existing API only after validation.
