# Corrected NN allocation comparison

Trial M_20261019_003; parent M_20261019_002 remains preserved under audit.
Verdict: **DEAD at Gate 3** (primary fresh comparison). Forward confirmation not run; production unchanged.

Same 176 months, February2012-September2026. Parameters chosen each February from preceding60 candidate months, using actual compounded gross total return. No IR, turnover, drawdown or cost objective.

## Fresh monthly portfolios

| Portfolio | CAGR | Total return | $1 becomes |
|---|---:|---:|---:|
| equal8 | 9.345% | 270.74% | 3.7074 |
| strong8 | 9.844% | 296.31% | 3.9631 |
| s1_softmax | 7.977% | 208.23% | 3.0823 |
| s1_sparsemax | 8.991% | 253.50% | 3.5350 |
| s1_entmax | 9.086% | 258.04% | 3.5804 |
| s1_positive | 9.790% | 293.48% | 3.9348 |
| mse_softmax | 7.212% | 177.70% | 2.7770 |
| mse_sparsemax | 4.938% | 102.77% | 2.0277 |
| mse_entmax | 6.677% | 158.05% | 2.5805 |
| mse_positive | 8.373% | 225.22% | 3.2522 |
| s2_softmax | 7.722% | 197.72% | 2.9772 |
| s2_sparsemax | 6.145% | 139.80% | 2.3980 |
| s2_entmax | 5.905% | 131.99% | 2.3199 |
| s2_positive | 7.652% | 194.87% | 2.9487 |
| s1_overall | 8.844% | 246.59% | 3.4659 |
| s2_overall | 8.011% | 209.63% | 3.0963 |
| combined | 9.261% | 266.57% | 3.6657 |
| challenger_only | 8.972% | 252.62% | 3.5262 |

## Matched retained baskets (secondary)

| Portfolio | CAGR | Total return | $1 becomes |
|---|---:|---:|---:|
| equal8 | 10.174% | 314.13% | 4.1413 |
| strong8 | 10.975% | 360.56% | 4.6056 |
| s1_softmax | 8.915% | 249.92% | 3.4992 |
| s1_sparsemax | 9.338% | 270.39% | 3.7039 |
| s1_entmax | 9.577% | 282.42% | 3.8242 |
| s1_positive | 12.262% | 445.46% | 5.4546 |
| mse_softmax | 8.952% | 251.65% | 3.5165 |
| mse_sparsemax | 5.359% | 115.04% | 2.1504 |
| mse_entmax | 8.822% | 245.56% | 3.4556 |
| mse_positive | 10.213% | 316.33% | 4.1633 |
| s2_softmax | 10.169% | 313.89% | 4.1389 |
| s2_sparsemax | 6.610% | 155.67% | 2.5567 |
| s2_entmax | 5.703% | 125.57% | 2.2557 |
| s2_positive | 8.510% | 231.31% | 3.3131 |
| s1_overall | 12.515% | 463.78% | 5.6378 |
| s2_overall | 6.800% | 162.44% | 2.6244 |
| combined | 12.003% | 427.25% | 5.2725 |
| challenger_only | 11.885% | 419.18% | 5.1918 |

## Corrections and interpretation

Every canonical, MSE-control and direct member is standardized over its eligible cross-section before equal-weight pooling. The primary comparison rebuilds every portfolio monthly. The secondary comparison uses the same eight-name admissible-basket and rank16 retention operator across all portfolios. Sparse maps can hold fewer than eight active positions within that basket.

Selectors carry their own basket through annual changes. Tuning evaluates continuously maintained fixed-candidate shadow paths; it never substitutes a shadow holding state into a selected strategy. The combined selector includes both matched controls; the forced challenger-only selector is reported separately.

The direct models trained on fresh allocations. Their retained-basket results are an execution diagnostic, not evidence that retention was included in the differentiable training loss. Original raw-score controls are separately labeled historical references. Original retention starts February2005; corrected matched basket warmup starts February2007.

The strongest retained family point estimate is Stage1 calibrated positive edge: 12.262% CAGR versus 10.975% for matched strong eight. The Stage1 overall selector has 12.515% CAGR; it is a predeclared secondary selector rather than an individual retrained model. Neither positive point estimate establishes future superiority.

All54 comparison intervals use the same10000 paired circular12-month block bootstrap family. These intervals condition on realized paths and do not bootstrap training or the whole research search. No primary fresh book clears both matched controls. Original factor screening/history inspection, current-vintage, survivor and index-close caveats remain.

Reused fits:1,800 shared MSE trajectories and21,600 direct fine-tunes, plus1,980 canonical member predictions. New training phases:0. Every cached member, prediction period, normalized pool, candidate, selected state path and return was verified.

Checks: 373 preflight, 12132 independent numerical, 78 browser/visual. The independent audit uses NaN-aware normalization, SciPy bounded-variable least squares, threshold bisection, independent state machines, scalar compounding and bootstrap multiplicities.

The audit initially used a trust-region constrained regression that left a tiny nonzero slope at a true zero boundary. A bounded-variable active-set solver reproduced the exact constrained solution, resolving the verifier disagreement. The frozen evaluator and all its results were unchanged.

Lesson: After fixing member score scales and matching holding rules, no fresh adaptive policy established improvement over both fresh controls; retained calibrated-edge allocation had a positive but uncertain historical estimate, so this does not settle every allocation objective.

Archived evidence includes all case returns and decisions (compressed), pooled full weight paths, all normalized score banks, source snapshot and validation records. The full all-case weight array and individual-member cache remain under the private run folder, with hashes and paths recorded in archive_manifest.json.
