# Full Timestral-209M With 234 ASADO Factors

User-authorized, preregistered methodology experiment `M_20261018_004`.
One fixed all-factor covariate arm, not another hill climb. No production
change or promotion, no paid services or market-data calls.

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
