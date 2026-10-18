# Genuine Multi-Start NN Hill Climb

Registered 2026-10-18 as **M_20261018_005**. The user explicitly selected a true
iterative multi-start search seeded by a smaller broad screen. The binding
specification is [PREREG_ITERATIVE.md](PREREG_ITERATIVE.md).
The earlier [DESIGN.md](DESIGN.md) exhaustive-sweep proposal is superseded.

**Launched locally 2026-10-18 13:19:59 PDT.** Detached runner and its process
survival were verified after the launcher exited. Half-hour native heartbeat
`nn-hill-climb-progress` is active. Read `progress.json` for current status;
this dated launch record is not a claim that the research has finished.
The isolated source snapshot is local commit `63cf461` (not pushed).

256 initial configurations, six starts per outer year, repeated complete
one-coordinate neighborhoods and steepest improving moves. At most eight
accepted moves or192 model configurations per path; a capped path is not
called a proven local optimum. Thirteen annual outer years, strictly earlier
inner selection,3/10/90-net fidelity, continuous own-holdings K8 portfolio.
Ceiling804,420 fits before cache reuse, not a promise to spend the entire cap.
All234 factors retained. No production model or pipeline changes.

Local benchmark:14 persistent one-thread CPU workers,8.025 fits/sec versus
6.713 for8 workers on the same90-job pilot. Batched GPU kernel timings are
not a validated full trainer and were not selected. Initial ceiling roughly
28 compute hours at pilot throughput, before overhead and nightly pauses;
adaptive duration is unknown until complete outer paths are observed.

39 preflight checks passed, including exact unchanged-trainer score parity,
all five loss families, multi-step moves, budget and plateau stops, and
future-label/feature/selector poisoning. Full pooled90-net,260-month baseline
reproduction passed before the search:1,980 nets, maximum pooled-score
difference1.74e-8, identical monthly portfolio returns and3.318931471702236%
annual gross active return. A separate baseline-only finalizer smoke passed
seven end-to-end checks plus49 automatic numeric checks, including zero
paired gap and the original basket engine's145-month3.963717921039895% result.
These known-answer tests are not new search-performance findings.

Code (isolated worktree):
`Data/work/experiments/timestral_zero_shot/worktree/experiments/2026_10_nn_hillclimb/`

Durable runtime and evidence:
`Data/work/experiments/nn_hillclimb_iterative/`

Read `progress.json` for LIVE status, stage, cached successful/failed fits,
completed outer years and ETA; `manifest.json` freezes inputs/code/search;
`events.jsonl` records complete evaluated neighborhoods and accepted moves.
SQLite is experiment-owned, not a production DuckDB. New submissions pause
06:00-08:30 America/Los_Angeles. A `STOP_REQUESTED` file requests a safe stop;
relaunching the same frozen command resumes cached work under an exclusive lock.

Final reports remain historical/exploratory. Automatic numerical and draw
validation runs at the end, followed by independent browser/ledger finalization.
Forward timestamped confirmation is required before any production promotion.
