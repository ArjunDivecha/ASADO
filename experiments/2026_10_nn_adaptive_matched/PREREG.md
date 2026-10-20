# Corrected adaptive NN comparison

Frozen amendment, 2026-10-19, before evaluating the corrected portfolios. User
authorized fixing holding-rule matching and ensemble scales, rerunning both
stages, past-only tuning, total-return selection and progress updates.
Parent trial M_20261019_002 remains under audit. Preserve its specification,
fits and results. This amendment does not turn inspected history into a holdout.

## Mechanism and reused fits

Adaptive allocation may use score gaps that a fixed eight-name basket discards;
direct compound-return training may improve those allocations if ensemble scales
and execution rules are consistent. Separate member aggregation, portfolio
construction and selection effects before drawing conclusions about objectives.

Reuse the parent's complete 1,800 shared MSE trajectories and 21,600 direct
fine-tunes. Their training losses already standardize each member's cross-section
and use only its preceding 53 training and seven validation months. Fixing
aggregation and execution does not require fitting those identical members again.
No new training, architecture, inputs, cadence or optimization settings are added.
Recover the canonical NN's 1,980 individual member predictions from the completed
cadence study's own SQLite cache. Snapshot only those canonical rows into this
run's private cache. Hash both cached inputs and frozen source contracts.
Use no production database or new market data.

## Consistent ensemble construction

For every model, month and eligible country cross-section, center and divide
each member's scores by its population standard deviation, floor 1e-8. Average
these standardized scores with equal weights across all members in the chosen
ensemble. For the retrained maps, standardize that ensemble cross-section once
more before applying its declared temperature/threshold. This operation uses
current scores and eligibility, never outcomes. Apply the same member aggregation
to canonical NN, matched MSE checkpoint controls and direct models.

Keep original raw-score-averaged equal-eight and strong-rank-eight portfolios,
both fresh and rank-16 retained, as separately labeled historical references.
They must reconcile to the prior figures; never silently rename normalized
ensemble controls as the original portfolios.

## Two matched holding conventions

PRIMARY `fresh`: all candidate maps allocate monthly across the complete eligible
universe, without retention. Equal eight selects the fresh top eight and assigns
1/8 each; strong rank eight selects the same fresh eight and assigns 8..1 /36.
Adaptive maps retain variable support and are not restricted to eight countries.

SECONDARY `retained8`: every policy first forms the same type of eight-name
admissible basket using its own score ordering: retain previous basket members
while their current global rank is <=16, fill remaining slots from the current
highest scores, and trim retained names by current rank if necessary. Apply the
weighting map only within this admissible basket. Equal and strong controls use
that exact basket operator. The basket state contains eight eligible names even
when a sparse map assigns some of them zero capital. Stage1 candidates all use
the canonical score ordering; stage2 candidates use their own normalized model
ensemble ordering. Score transforms are computed over the full eligible universe
before restriction, so basket restriction does not silently change temperature.

This secondary arm measures behavior within the existing eight-name retention
framework; it does not test variable breadth or claim that training differentiated
through retention. The direct loss trained on fresh allocations, matching the
primary arm. Report the two arms separately; never use a retained benchmark as
the sole control for a fresh challenger.

All candidate retention paths initialize empty in February2007 and run continuously.
Each selected policy also carries its OWN basket state across annual switches.
During the initial 60-month tuning warmup use the lexicographically first allowed
candidate. At an annual switch carry that policy's prior basket into the chosen
candidate's current score ordering; do not splice a shadow candidate's holdings
into the selected policy. Tuning uses each fixed candidate's causal shadow path.
The original historical-reference portfolios retain their original February2005
initialization, explicitly separate from these matched comparisons.

## Candidates and information boundary

Same frozen v6d243 inputs and 34-country/date-eligible universe. Same common
evaluation February2012-September2026, 176 months. Candidate histories start
February2007. Outer choice every February uses preceding60 candidate months,
then applies the chosen rule for the next12 months, final period eight months.

Stage1: softmax, sparsemax, entmax1.5 at temperatures [.25,.5,1,2,4,8], and
calibrated positive edge at hurdles [0,.0025,.005], each with cross-sectional or
lagged trailing-dispersion scales: 42 candidates. Positive-edge calibration is
nonnegative-slope OLS on preceding24-to60 months of canonical out-of-sample
scores and excess-return labels, equal total weight per month. Preserve parent's
initialization and zero-edge equal-weight fallback within the admissible universe.
No ranking-only substitution or return-based score normalization.

Stage2: softmax/sparsemax/entmax1.5 at [.5,1,2], positive part at [0,.5,1],
12 direct models and 12 corresponding MSE/growth-stopped controls. Positive-part
direct scores are allocation logits, not calibrated expected returns.

Select among each family's settings using preceding60 mean log actual portfolio
gross returns. Ties within1e-12 use lexicographic candidate ID. No IR, turnover,
volatility, drawdown or cost penalty, tie-breaker or gate. No leverage or cash timing.

Report 18 books per arm: two matched controls; four Stage1 family selectors;
four direct family selectors; four matched MSE family selectors; Stage1-only and
direct-only overall selectors; a combined selector including all42 Stage1,
12 direct AND the two matched controls; a challenger-only combined selector for
diagnosing the parent's forced-switching design. The incumbent-inclusive combined
selector remains strictly past-only and is not guaranteed to beat its controls.
The MSE checkpoint controls are secondary and are not combined-selector candidates.

Repeat full selection for pooled90, individual30-net draws0/1000/2000, and the
three leave-one-draw-out60-net ensembles. All averages operate on member-normalized
scores before applying portfolio maps. Report CAGR, total return, terminal wealth,
fixed88-month halves, 2020+, calendar years, holdings and all candidate/choice paths.
Do not substitute a hindsight best candidate for a selected policy.

## Inference and gates

Nine primary fresh books = four Stage1 families, four direct families and the
incumbent-inclusive combined selector. Make 54 declared comparisons: those nine
versus both matched fresh controls (18); their retained8 counterparts versus both
matched retained8 controls (18, secondary); and the nine fresh policies versus
both original raw-score buffered controls (18, historical-upgrade reference).
Use one family of simultaneous intervals across all54 comparisons: 10000 paired
circular12-month block resamples, seed20261019, recomputing CAGR each time;
ordinary percentile and centered/max-studentized simultaneous95% intervals.
Intervals condition on realized strategy paths, not a bootstrap of full retraining
and selection. Earlier inspected history and methodological changes remain caveats.

Gate1: frozen hashes, complete cached members, exact original-reference replay,
affine scale invariance, common holding operator, future-outcome poisoning.
Gate2: independent reconstruction of member means, every choice and retained
state path, weights/returns/wealth, bootstrap intervals, desktop/mobile report
with working plots/downloads and no page overflow. Gate3: matched historical
improvement requires a primary fresh policy's simultaneous lower CAGR-gap bounds
above zero versus both matched fresh controls. Separately report whether it also
clears both original buffered controls; do not equate those conclusions.
Gate4: timestamped forward confirmation before deployment, not run. Historical
success is WATCH maximum. Otherwise no established matched improvement, not a
universal rejection of every objective. Production remains unchanged.

## Execution

Own source/results under experiments/2026_10_nn_adaptive_matched; own scratch and
private caches under Data/work/experiments/nn_adaptive_matched. Existing isolated
Python environment. Exclusive lock and frozen evaluation-source hashes; never
mix source revisions or silently retry failed computations. Respect STOP_REQUESTED
and 06:00-08:30 America/Los_Angeles quiet window. Record fit reuse separately from
new computation; all23,400 training phases are inherited, zero new phases claimed.
Validate, archive with readback hashes, then record the registered verdict via the
methodology ledger API. Keep the original audit hold and evidence intact.
