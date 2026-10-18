# Timestral-209M Full Model (2026-10-18)

User-requested follow-up to the 123M trial. Full 209,312,256 parameters,
float32 weights, no quantization, no local fitting. Registered before inference
as `M_20261018_002`; same family, second trial, unchanged data and settings.

Fixed-34 primary sample (2014-09 to 2026-09, 145 months):

| Model | Top-eight / rank-16 buffer active return | Plain top-eight active return |
|---|---:|---:|
| Timestral-123M (previous trial) | +1.63%/year | +0.62%/year |
| Timestral-209M (full model) | +1.62%/year | +1.49%/year |
| Pooled T2 NN | +3.96%/year | +2.48%/year |

All are gross arithmetic annualized excess over equal-weight 34.
209M minus NN, buffered: -2.34 percentage points/year; NW t=-1.05;
95% block-bootstrap interval [-6.73,+1.64]. Failed registered improvement gate 4.
No statistically decisive difference; no demonstrated superiority to NN.

Full-history supplement, 260 months, varying 32-34-country baseline universe:
209M +2.23%/year, 123M +1.53%, NN +3.32%. The larger model helped the supplement
and unbuffered point estimates, not the primary buffered return.

Open `results/report.html` for full results. Metadata and checks are in
`results/manifest.json`, `summary.json`, and the validation JSON files.
All 56 checks passed: 46 inference/evaluator, 8 independent statistical/artifact,
2 desktop/mobile browser validations. Inference took about 42 seconds on CPU.

Reproduce using the isolated experiment code and environment, setting
`TIMESTRAL_ARM=209` for each command:

`Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_timestral/`

Scripts: `prepare.py freeze`, `prepare.py download`, `run.py`, `evaluate.py`,
`verify.py`, `archive.py`. Freeze and inference create new directories and fail
if evidence already exists; preserve existing runs. Model cache and raw output
are in `Data/work/experiments/timestral_zero_shot_209/`.

The original 123M trial and immutable preregistration remain separate. No
hyperparameter search was run. The follow-up was chosen after seeing 123M
results, so it is not an untouched holdout. Pretraining overlap is unknown,
the universe is survivor-selected, returns are revised source observations,
and execution marks are monthly index close-to-close rather than next-open ETF
fills. No production model changes or promotion.
