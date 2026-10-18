# Genuine Multi-Start NN Hill Climb

2026-10-18. User explicitly chose true iterative multi-start hill climbing,
then requested the full run locally on the fastest validated setup, with
progress and ETA updates. This specification SUPERSEDES the earlier exhaustive
9,000-configuration DESIGN.md proposal; do not run that sweep as this trial.
No new NN portfolio outcomes have been computed to choose this design.

## Fixed Evidence And Purpose

Hypothesis: interactions among architecture, regularization, history horizon,
training loss and stopping criterion can improve country-return ranking when
discovered by repeated neighbor moves on strictly earlier walk-forward data.
Test the selected algorithm, not a full-history hindsight winner.
Same frozen234-factor v4 NN panel and11 presence inputs, clipped+/-5,
zero-imputed; unchanged lags/fill. Label for D is realized return in D, and
training/stopping labels must be strictly<D. X_D is available at origin D.
NN control stays in production and is independently replayed from saved scores.
Prior NN and Timestral historical outcomes are known; no untouched holdout claim.

Primary145 months fixed34, September2014..September2026. Thirteen annual
February outer origins2014..2026. At each origin, low-fidelity screen uses the
preceding three full annual February-to-January forecasts; the climb and final
decision use the preceding five years. Every inner forecast trains exclusively
before its OWN origin. Refits always use only earlier labels. Common per-draw
12% historical stopping months and original canonical fold seeds. No random
cross-validation of outer outcomes. No new feature selection or universe search.

## Screen And State Space

Select256 unique core model configurations BEFORE outcomes: original baseline
plus255 seeded-random configurations from the9000-grid in DESIGN.md (seed20261018,
exclude baseline from sampling). All four K8 buffers evaluated for every screen
model. Three nets per annual inner fold, one from each draw0/1000/2000.
This is only an initial screen, not a9000-grid sweep.

Climb neighbors change ONE active coordinate, holding every other setting fixed:
hidden[64/32,128/64,256/128,512/256,256/128/64]; dropout[0,.15,.3];
wd[0,.001,.01,.1]; lr[.0003,.001,.003]; history[36,60,120,240,expanding];
loss[MSE,Huber,soft8,MSE-then-soft8,MSE-then-dual8/16]; stopping[soft8,dual];
activation[GELU,ReLU,SiLU]; LayerNorm[off,on]; batch-months[8,16,32,64];
patience[15,30,60]; gradient-clip[1,5]; source-presence[off,on];
soft-training tau[.25,.5,1] only when relevant; Huber delta[.025,.05,.1]
only for Huber; buffer[8,12,16,20]. All234 economic features always retained.
Canonicalize inactive tau=.5 and delta=.05 to avoid duplicate fake trials.
Max300 epochs per phase; two-phase restores best MSE checkpoint, resets stopping
score, retains optimizer/LR. No cost or turnover penalties.

## True Iteration

Six starting states per outer origin: baseline M16, best state in each of the
five loss families from the coarse screen, then fill duplicates with next-best
distinct model configurations. Use best screen buffer for each nonbaseline
start. Rank by earlier gross active return; deterministic configuration ID ties.

For each start, evaluate its ten-net, five-year inner objective. At each step,
evaluate ALL one-coordinate neighbors at this same fidelity; move to the best
neighbor only if annual gross active return improves by at least .05 percentage
points/year. Repeat from the new state, until no improving neighbor remains,
eight accepted moves occur, or192 unique model configurations would be exceeded
by the next complete neighborhood. No partial neighborhood winner on cap.
Buffer-only neighbors reuse forecasts and do not spend another model fit.
Record every tested state, objective, move, parent, and stop reason. Capped
paths are budget-limited, not proven local optima. Paths may share immutable
cache entries but never substitute a later outer year's outcomes.

Ten nets =4 from draw0,3 from draw1000,3 from draw2000. Finalists are six
terminal states plus baseline (deduplicate), at90 nets/fold,30 per draw.
Choose best earlier five-year active return at90-net fidelity. If its paired
2000-rep circular12-month-block-bootstrap lower95% bound over the90-net baseline
is not positive, retain baseline for that outer year. Seed20261018. The inner
bootstrap is a fallback rule, not a significance claim for an adaptive search.
Final chosen settings are refit at the outer origin with90 nets and fixed for
the following year. Monthly X_D changes; weights do not refit until February.

The primary selected book starts empty in September2014, carries OWN holdings
across model/buffer switches, and uses K8 equal weights throughout. Never splice
candidate books. All candidates use the original NN eligible-country set and
same benchmark. Full260-month control replay is a reproduction check, not a
fabricated260-month nested-climber performance curve.

## Budget And Runtime

Screen requires256x15 shared annual origins x3 seeds=11,520 fits.
Climb upper bound6x192 model configs x13 outer origins x5 inner origins x10
seeds=748,800, before cross-path/fidelity cache reuse. Finalists<=7x13x5x90
=40,950. Chosen outer refits<=1,170. Baseline full replay<=1,980.
Core experiment ceiling804,420 net fits, not an obligation to spend the cap.
Timing pilots are logged separately and have no portfolio selection outcomes.
Any later refit-cadence/null/full-fidelity-grid experiment requires separate
scope/registration; none is silently added to this run.

One parent writes an experiment-owned SQLite prediction cache, with exact
config/data/code/origin/seed keys, cropped OOS forecasts, failure rows and
transactional checkpoints. No hundreds of thousands of small Dropbox files.
No connection to either production DuckDB. One-thread CPU workers; GPU allowed
only if an equivalent COMPLETE trainer is faster and passes baseline/gradient/
stopping checks. A batched MSE timing probe is not that certification.

Pause new fit submissions06:00..08:30 America/Los_Angeles to protect nightly
production. Finish in-flight small jobs and resume automatically at08:30.
Report actual cached/completed fits, moves, stage, elapsed time and throughput.
ETA must distinguish estimated adaptive work from the worst-case budget ceiling,
and include quiet-window pauses. Persist progress/ETA for monitoring.

## Tests, Verdict And Limits

Before launch: original baseline exact-score parity; all five losses finite
and genuinely dispatched; unknown objectives fail closed; baseline pooled90-net
full260-month replay matches saved scores/holdings; source hashes; deterministic
screen; neighbor uniqueness/canonicalization; known-answer multi-step climb;
no-improvement and capped stops; all-future-outcome poisoning at every selector
layer; inherited baseline fallback; carry holdings through parameter switches;
independent HAC/wealth metrics and source clock checks. Baseline full replay
is the first stage; a failed check prevents the research stages from running.

Methodology gates:1 provenance/control reproduction;2 causality, complete
accounting/search records, valid continuous portfolio;3 primary selected-minus-NN
>=.50 points/year,NW t>=2, positive lower95%10000-rep block-bootstrap bound,
>=6/11 positive complete calendar years, >=2/3 matched30-net draws positive and
positive paired gap after removing any one draw;4 timestamped future paper-book
confirmation required before production promotion. Historical passing is WATCH
at most; failures recorded without claiming universal NN/model rejection.

Unknown source revisions, full-history factor screening, survivor universe and
prior researcher knowledge prevent clean historical alpha claims. Monthly index
close-to-close research marks, one-month hold, no extra execution lag after the
origin boundary; not tradable next-open ETF fills. Gross Sharpe>1.5 triggers
lag/hold diagnostics. No paid compute, brokerage actions or production changes.
No false adaptive-search p-value from a bootstrap conditional on the shortlist.
Save complete path/promotion/failure records and stage-specific fidelities.
