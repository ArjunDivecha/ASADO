# Timestral-123M Zero-Shot Challenger (2026-10-18)

**Result: no demonstrated improvement over the current T2 NN.**
Methodology trial `M_20261018_001`, family `pretrained_time_series_country_rank`,
failed its pre-registered paired-improvement gate (4).

Primary fixed-34 sample, September 2014 to September 2026 (145 months):
buffered top-eight annual gross active return +1.63% Timestral versus +3.96% NN.
Paired difference -2.33 percentage points/year, NW t=-1.05; 95% block-bootstrap
interval -6.66 to +1.69 points/year. The observed underperformance is not
statistically decisive; this is a failure to show improvement, not proof that
every Timestral application fails.

Full 260-month supplement: Timestral +1.53% versus NN +3.32%; variable baseline
universe. Original pooled 90-net NN return reproduced exactly (+3.318931%).

- Open `results/report.html` for tables, cumulative-return charts, annual results,
  forecast calibration, and caveats. This is a standalone local HTML file.
- Frozen data/model/code provenance: `results/manifest.json` and `results/PREREG.md`.
- Validation: 53 numerical/accounting checks plus desktop/mobile browser checks.
- Inputs/weights and raw inference outputs:
  `/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/work/experiments/timestral_zero_shot/`.
- Experiment code is isolated on branch `codex/timestral-zero-shot-20261018`, at
  `Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_timestral/`.
  Source files: `prepare.py`, `run.py`, `evaluate.py`, `verify.py`, `archive.py`.

One pinned model, no covariates, expanding return-only context ending strictly
before each target; one-month median forecasts; equal-weight 8, rank-16 buffer.
Code, model, preregistration and frozen inputs are hashed. No production changes,
paid inference, Bloomberg pulls, local retraining, parameter search, or promotion.

Execution is the existing T2 monthly index close-to-close research return surface,
not a next-open executable ETF backtest. Unknown pretrained-model overlap and
the inherited survivor universe/revised return history limit historical claims.
