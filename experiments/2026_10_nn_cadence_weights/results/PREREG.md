# NN cadence, validation objective and portfolio construction

Frozen design, 2026-10-19. User authorization: "Yes do all of this."

## Question and prior evidence

More frequent estimation may incorporate changes in the relationship between observable
country characteristics and subsequent relative returns. Stable validation membership and
date-indexed random seeds allow cadence to be compared without changing the fitted model
at shared origins. Ranking-based validation may improve the full cross-sectional ordering;
smooth allocation may use that ordering more effectively than an eight-name equal-weight book.

Prior: the October 14 v4 monthly test earned 2.57% active versus canonical annual 3.32%,
but annual reconstructed from the monthly-fit grid earned 2.63%. Its fold-number seeds
confound the canonical comparison. Prior rank sizing increased return and tracking error
together. October 18 multi-start retuning failed its improvement gate. These are known
negative priors; this study tests controlled cadence and construction on corrected v6d.
Graveyard sources checked: hypothesis and methodology ledgers, experiment results,
ASADO lessons, Investment Learnings INDEX and Research-Agenda-2026-07-v2, and T2 NN
issue2/issue4/issue5/issue6 records. This is a distinct methodology replication/extension.

## Frozen inputs and comparator

Copy the existing v6d_prod panel, 232-factor manifest, three original annual prediction
files, original trainer and basket engine into the experiment's own frozen directory.
No new data, re-screening, live DuckDB, production changes, or paid compute.
Use the production recipe: 232 features plus source-presence indicators, clipping +/-5,
missing zero, GELU 256/128, dropout .15, AdamW lr .001, decay .01, MSE, batch32,
max300 epochs, patience30, clip5, three draws x30 nets, trailing60 completed months.
Reproduce all22 original annual folds (1,980 fits), per-draw scores within1e-5 and
identical holdings/returns, before running challengers. Recorded pooled baseline
active is 3.1195401358056496% over February2005-September2026.

## Training arms

1. canonical: reproduced original annual February fits, original seeds/splits.
2. soft: independent monthly fits, original soft-top8 early stopping.
3. rank: same monthly initialization seeds, splits and MSE training, but mean monthly
   Spearman rank correlation for early stopping; ties use average ranks, constant
   score/target rows contribute zero, tolerance1e-6 and patience30 unchanged.
4. warm: monthly soft stopping, initialized from the preceding month's selected weights;
   AdamW moments reset each month, same learning rate/budget. First month equals soft.
   Earlier weights retain information older than60 months: explicitly a different effective
   history, not a pure cadence effect. Validation months must NEVER have been training
   months in that chain.

For soft/rank/warm, validation membership is permanent: each draw uses seven residues
chosen without replacement from a60-month cycle with RNG seed20261019+draw. Every
trailing60-month window therefore contains exactly7 validation months; overlapping
months never change roles. Training seeds hash the fixed namespace, calendar origin,
draw and member, not fold number, cadence or stopping metric. Warm paths reseed their
dropout and batch order using the same origin rule. All labels used are strictly before
the prediction origin. Return availability and lag conventions match the frozen panel.

Derive annual(February), quarterly(Feb/May/Aug/Nov), and monthly score series from the
SAME fitted soft/rank monthly bank. Score current features with the latest eligible
model for each schedule. Warm is monthly only. Canonical plus seven alternatives.
No cadence/metric/hyperparameter selected adaptively on the evaluation outcomes.
Total new fit budget:1980+23400+23400+23310=72090; warm's first90 reuse soft states.

## Portfolio rules (fixed across all eight score series)

Every portfolio is long-only, fully invested. Scores do not use realized returns to
select eligible names. Match the frozen panel's country inception schedule:32 eligible
countries initially,33 from December2006,34 from September2014; no later missing rows.
All eligible rows must have finite scores and labels. The benchmark is equal-weight
over the same eligible countries; absent pre-inception rows are excluded from training.

- equal8: original8 holdings, retain while rank<=16, each12.5%.
- mild8: same held set as equal8; within-held descending ranks weighted linearly
  from1.35 to.65, normalized (16.875% to8.125%).
- steep8: same held set, weights8..1 divided by36 (22.22% to2.78%).
- broad16: monthly top16, descending rank weights16..1 divided by136 (max11.765%);
  no buffer, smooth taper toward zero at boundary. Same-data equal-weight16 is
  an additional diagnostic only, not a selectable candidate.
- invvol8: same held set as equal8, weights proportional to1/sqrt(trailing36-month
  realized volatility), strictly shifted, minimum12 observations, volatility floor1e-4.

All eight score series x five rules =40 reported books (39 noncanonical comparisons).
For primary260-month comparison, initialize empty in February2005 and carry holdings
continuously. Also report September2014-September2026 (145months) as a fixed secondary
window using continuous holdings; a separate reset-to-empty sensitivity supports
comparison with the previous hill-climb report. No spliced best annual portfolio.

## Metrics, comparisons and gates

Primary gross active arithmetic return/year versus equal-weight34, paired differences,
HAC Newey-West t(lag6), 10,000-rep circular12-month block bootstrap CI, CAGR, IR,
tracking error, absolute/relative drawdown, annual results, rank IC, precision8,
effective holdings, concentration and turnover (diagnostic, never a penalty).
Report pooled90, three30-net draws, three leave-one-draw-out60-net cases.
Report full260 months, 2005-2014, 2015-2026 and last2020-2026 without selecting an era.

Prespecified mechanism contrasts: soft monthly vs soft annual; soft quarterly vs soft
annual; rank vs soft at each of three cadences; warm monthly vs soft monthly; and
four weighting changes vs equal8 within each of the eight score series. These38
paired contrasts plus39 comparisons to canonical form one77-comparison family.
For simultaneous inference, use centered bootstrap paired-mean errors standardized
by each series' bootstrap SE; max absolute statistic across all77 contrasts gives
the95% simultaneous CI. Report ordinary CI as descriptive alongside simultaneous CI.
Zero-variance contrasts get exact point intervals. Do not call an unadjusted best
cell statistically established. Rank IC is a diagnostic, not a substitute for returns.

Gate1: inputs/source hashes and complete baseline reproduction pass.
Gate2: chronology/future-poison tests, shared-fit identity, stable validation assignment,
complete fit/draw counts, warm ancestry, basket replay, finite scores, statistics and
desktop/mobile report checks pass.
Gate3: an alternative earns historical WATCH only if full-period active improvement
versus canonical >=0.50pp/year, its simultaneous lower95% bound>0, at least two of
three draw gaps positive, all three leave-one-draw-out gaps positive, and both fixed
2005-2014 and2015-2026 gap means positive. Otherwise no demonstrated improvement/DEAD.
Mechanistic claims require their own simultaneous interval to exclude zero.
Gate4: new timestamped forward confirmation required for any deployment; not run here.

No historical result is an untouched holdout: prior screened inputs, revised data,
survivor universe and known outcomes remain limitations. Monthly index close-to-close
marks are not proof of ETF execution performance. No production adoption is authorized.

## Operations

Reuse the isolated Timestral worktree, in a new experiment folder. Own frozen data,
SQLite fit cache, source hashes, single-process lock and incremental progress.14
one-thread CPU workers; observe06:00-08:30 America/Los_Angeles quiet window and
STOP_REQUESTED. First verify trainer parity and future poisoning; estimate duration
from representative completed fits. Numerical failures stop the study, never form
partial ensembles or silently retry. Report progress and updated ETA during execution.
Save complete numeric tables, audit evidence, interactive offline HTML, then archive
small artifacts in this directory and record the methodology verdict via the ledger API.
