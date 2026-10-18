# Full Timestral-209M With 234 ASADO Factors

User-authorized, preregistered methodology experiment `M_20261018_004`.
One fixed all-factor covariate arm, not another hill climb. No production
change or promotion, no paid services or market-data calls.

## Completed Result

Full209M with all234 covariates completed all260 forecast dates in34.1 minutes
on the local Mac GPU, with float32 weights/activations and CPU-parity checks.
Primary145-month gross annual active return: covariate Timestral +1.588%,
matched return-only Timestral +1.641%, pooled NN +3.964%. Covariates minus NN:
-2.376 points/year, NW t=-1.271, 95%12-month-block-bootstrap interval
[-5.670,+1.136]. No demonstrated improvement; not conclusive inferiority.
Covariates minus matched return-only: -0.053 points/year, effectively unchanged.

The full260-month supplement also lagged NN: +1.299% versus+3.319%, although
the covariate arm beat its matched return-only control's -0.169% point estimate.
Verdict DEAD at the registered improvement gate4, not a universal model kill.
82 checks passed:57 numerical/inference,22 independent saved-output/accounting,
3 browser checks. See results/report.html, summary.json and completion.json.

## Frozen Design

Each country has one raw monthly-return target and its own 234 ASADO factor
channels, using exactly the frozen v4_pit_slow_ffill NN factor list. Context:
60 preceding months. Known covariates include the source-lagged current
factor row available at the forecast origin; target context excludes that
month's realized return. Features clip at +/-5 as in NN; native Timestral
NaN masks replace NN's zero imputation and source-presence channels.

Full 209,312,256-parameter float32 checkpoint, symmetric averaging on,
median score, eight equal-weight holdings, retain while rank <=16. No
training, feature pruning, scaling/grid/score search, or NN blending.

Primary: fixed 34 countries, 145 months, September 2014 to September 2026.
Supplement: February 2005 to September 2026, 260 months, varying eligible
universe matching NN. Independently initialize each sample's books empty.
Comparators: pooled 90-net NN, matched return-only Timestral context60/
independent/raw/symmetric/median/M16, original default Timestral-209M.

Isolated source and preregistration:
`Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_timestral/`
on branch `codex/timestral-zero-shot-20261018`. Shared pinned model/frozen
corpus: `Data/work/experiments/timestral_zero_shot_209/`, read-only.
Own scratch: `Data/work/experiments/timestral_covariates_209/`.

Run with the experiment's `.venv/bin/python`:
`covariates.py preflight`, `covariates.py infer`, `cov_evaluate.py`,
`cov_verify.py`, then `cov_archive.py` after actual browser validation.
Local GPU acceleration requires CPU-parity checks and preserves float32
weights/activations; original float64 scaling statistics run on CPU.

After completion, open `results/report.html`, `RESULTS.md`, `summary.json`,
`completion.json`, holdings and monthly comparison CSVs. The report retains
all 234 factor definitions, coverage, paired statistics and provenance.

Historical aggregates already viewed, unknown pretraining overlap, revised
inputs, inherited full-sample NN factor screening and survivor-selected
universe prevent clean alpha claims. Execution is monthly index-space
close-to-close, not next-open ETF fills. Evaluate gross without cost gates.
