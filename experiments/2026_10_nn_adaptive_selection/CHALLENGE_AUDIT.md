# User-challenged result: methodological audit

2026-10-19. Trial M_20261019_002 remains registered and UNFINALIZED. No verdict,
completion record or production change has been made. The frozen preregistration,
inputs and member fits have not been changed. This is a diagnostic report, not a
revised optimized strategy or a new positive result.

## Conclusion

The recorded returns reproduce the exact policies specified and implemented.
That does not establish that alternative allocation/training objectives themselves
are inferior. Two material design limitations need a controlled follow-up before
that interpretation is defensible.

## 1. Holding persistence was not held constant

The frozen controls retain holdings while they remain within global rank 16.
Challenger maps are stateless and reconstruct allocations each month. This was
declared in the preregistration, but the size of the effect was not isolated in
the headline comparison.

Same original scores, dates, returns and eight-name weighting formulas, changing
only the retention rule; February 2012-September 2026:

| Weights | Existing retained basket CAGR | Fresh monthly basket CAGR |
|---|---:|---:|
| Equal eight | 10.9183% | 8.8032% |
| Strong rank eight | 11.5305% | 9.5681% |

This explains about two percentage points of annualized return difference in
these controls. It does not prove any challenger wins, or account for its entire
gap. Both retained and fresh controls are needed to distinguish total-system
replacement performance from the weighting mechanism.

## 2. Training and ensemble construction have inconsistent score scales

Each direct training objective standardizes each member's scores before mapping
them into weights. Positive scaling and a common offset therefore leave that
member's allocation and validation objective unchanged (away from the numerical
floor). The ensemble instead averages raw scores, then standardizes once.

An invariance test multiplied one member's scores by 100 and added 3. Its own
weights changed by at most 4.5e-16, but ensemble weights changed materially for
every objective. This is a diagnostic transformation, not a strategy result.

In the actual unmodified fits, members' score-dispersion coefficients of variation
average 0.40-0.54 across configurations. Standardizing members before averaging
changes the mean absolute weight difference by 0.051-0.254 (equivalent to moving
2.6%-12.7% of capital, since the absolute differences count both sides). Returns
of that alternative ensemble have deliberately NOT been evaluated in this audit.

Raw-score averaging is meaningful for calibrated MSE forecasts but is not neutral
for members trained with scale-invariant allocation objectives. A corrected
comparison should fix the member score scale before pooling, or train through the
actual ensemble allocation. This finding alone does not prove better returns.

## 3. The 3.19% figure is a selector, not a retrained NN

It belongs to the policy that annually chooses among 42 allocation and 12 direct
objective configurations using the prior five years. The existing controls were
excluded from its candidate set by the frozen specification. It was therefore a
forced challenger selector, not an incumbent-preserving optimizer.

The strongest individual retrained family policy was softmax at 8.4727% CAGR.
The best fixed allocation over the full evaluation window was sparsemax/cross/T8
at 10.0834%, but that is hindsight descriptive and is NOT a valid selected result.
These numbers separate model performance, holding rules and selection decisions;
they must not be conflated.

## Checks that still stand

- Exact replay of both original 260-month control-return histories.
- 1,800 complete member jobs and 23,400 training phases; no fit failures.
- Training and selection indices, allocation formulas, return compounding,
  member-score aggregation and confidence-interval arithmetic independently checked.
- One float32 intermediate aggregation discrepancy was corrected before this
  challenge; it did not change two-decimal reported CAGRs or fix these design issues.
- 7,587 numerical checks passed. Those checks validate implementation/accounting,
  not whether the chosen comparison isolates the intended economic mechanism.

## Required next comparison

Freeze a separate amendment before new outcome evaluation. Retain the original
results as a historical record. Add fresh-eight controls alongside the existing
buffered controls; evaluate normalized-member direct ensembles and matched MSE
controls; separate allocation, training and selector effects. Keep all tuning on
past data and use gross compounded total return only. An incumbent-preserving
selector, if tested, is a separately declared policy, not a relabeling of 3.19%.

Evidence: `code/challenge_audit.py` and
`Data/work/experiments/nn_adaptive_selection/challenge_audit/{summary.json,ensemble_scale.csv,scale_invariance.csv,fixed_candidate_descriptive.csv}`.

## Corrected comparison completed

The user authorized both corrections and the rerun. Amendment M_20261019_003
completed on 2026-10-19 with member-normalized ensembles and separately matched
fresh and retained-eight execution. The original specification and fits remain
preserved here. Corrected results and validation:
`experiments/2026_10_nn_adaptive_matched/results/report.html` and
`experiments/2026_10_nn_adaptive_matched/results/completion.json`.
