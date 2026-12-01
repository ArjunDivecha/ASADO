# ASADO monthly collection and NN publication

The installed `com.arjundivecha.asado-monthly` job runs `scripts/monthly_service.py` hourly and at load/login. The service checks readiness, dispatches one gated monthly worker, then refreshes readiness. This replaces the readiness-only deployment of October 13. User authorization: October 14, 2026, 00:28 PDT, Sentinel_4ce29c054d9c8191ac4d25006590362e, recurring collection through validated NN publication, with backups, duplicate protection, failure alerts and no automatic retry. Nothing places trades.

Canonical root: `/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO`.
NN root: `/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN`.
Configuration: `config/monthly_worker.json` and `config/monthly_readiness.json` under the canonical root. Plist source: `launchd/com.arjundivecha.asado-monthly.plist`; installed copy: `/Users/arjundivecha/Library/LaunchAgents/com.arjundivecha.asado-monthly.plist`.

## Trigger and month semantics

The first eligible trade month is November 2026. The first hourly tick after November 1, 00:00 Pacific, or a later login/wake, can claim that month. The schedule coalesces missed ticks and never automatically backfills intervening months. It starts no work between 04:00 and 08:30 Pacific; earlier work has a two-hour maximum and must finish before 06:00 or month rollover. An existing producer or NN lock defers before claiming.

Trade month M uses completed observation month M-1. T2/GDELT availability labels are M; the 29 selected Bloomberg inputs use observation label M-1. Realized 1MRet must reach M-1 for all 34 countries. November therefore needs October observations, and October's accepted September-observation result is an immediate producer no-op.

A tick does not prove that source observations exist at midnight. The first claimed attempt can stop on unavailable Bloomberg infrastructure, unpublished source data, quota refusal, validation failure or runtime deadline. It records the failure and alerts; later hourly ticks cannot repeat collection. Successful acceptance is also a durable no-op. Source pins, previous accepted holdings/output hashes, required input files, annual model allowlist and disk headroom must pass before providers.

## Bounded execution and coverage

The worker takes the monthly singleton and existing pipeline, loop, repair and NN publication locks. It verifies backups of every possible publication target before collection. It uses the shared gated OpusBloomberg `.venv/bin/python`, preserving the original hard-stop and request gates. The frozen scope is T2 352 names/1109 security-field-currency pairs plus Bloomberg 186 names/254 pairs: union 521 names including AAPL, 1363 historical hits plus at most 10 setup/ping hits. Dates are derived from completed observation months; historical blueprint dates are not request dates. There is no ticker discovery, fallback request or repeated history request. Local quota previews reserve nothing. October's ASADO accounting includes ASADO64 + recovery_collect.py45 =109/150; ledgers are never rewritten or cleared.

Bloomberg must already be available. The wrapper permits canonical read-only setup inspection and prevents VM startup, login, portproxy/firewall changes and failed-setup retries. T2/P2P/GDELT/Bloomberg outputs are staged below `Data/monthly/runs/<run>/`; GDELT requires every completed-month day at 96/96 GKG archives, with no HTTP retry. P2P uses the existing certified completed-month cache or a single monthly Yahoo download per mapped ETF. The controller terminates only its own child process group at the deadline.

Existing observed history is preserved. Current input labels are appended, and only previously NULL forward returns whose windows have completed may be realized. Every original warehouse table is checked; 31 unrelated tables receive no additions. No daily panels or loop database are publication targets. External/slow-source collectors, graph rebuilds and optimizers are outside this NN-core profile.

The existing NN source aggregate gate remains 90% of the trailing-12 observed-month mean. Empty selected Bloomberg/GDELT inputs block; sparse T2 variants warn. October has eight missing T2 dimensions (CS/TS GDP, Budget Def, Current Account and Bloom Country Risk), retained as zero by the existing NN preprocessing. The 26 lagging slow-source dimensions and two thin CPI variants remain explicit warnings. Existing T2 Fill=P cells and cached annual World Bank denominators are recorded as source lineage warnings; their availability labels do not certify fresh monthly underlying observations. Accepted-with-warnings never means full coverage. This worker does not alter lags, imputation, factors, network formulas or basket rules.

Two separate NN sandboxes score the same immutable snapshot using the same validated existing model cache and prior holdings. All 34 scores, eight weights and contract metadata must agree before native workbook packaging. `--existing-models-only` forbids training. Only the validated `fold_2026-02` model hashes are allowlisted; February 2027 will stop before collection until a separately validated model is authorized. Manual NN commands now honor the same production lock; sandbox commands use their own locks.

## Publication, receipts and alerts

Publication uses a closed destination list, verified original backup hashes, staged hashes, a PREPARED-before-rename journal, file fsync/atomic replacement and canonical hash checks. Complete exclusive acceptance is published only after all validation. A failure before acceptance rolls back known replaced bytes; a later writer's conflicting bytes are never overwritten. Interrupted attempts perform only rollback/reconciliation when locks become free, then stop without recollection. Completed acceptance is not undone for a later status/log failure.

Authoritative runtime evidence is under `/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/Data/monthly/`: `status.json`, `status.md`, `attempts/YYYY-MM.json`, `runs/<run>/`, `accepted/YYYY-MM.json`, `tickets/YYYY-MM.json`, append-only events/alerts, deduplication state and launchd stdout/stderr. Runs retain backup manifests, exact wire/reply receipts, stage/preservation gates, two sandbox logs, score parity, publication plan/journal and canonical NN receipt paths. Preserve this directory and the original recovery backup across warehouse rebuilds; there is no automatic deletion policy.

A changed failure/gap set requests a native macOS notification; durable alerts remain authoritative if macOS suppresses delivery. NightWatch's `overseer/asado_monthly_health.py` reads this monthly evidence independently of daily green, reports accepted gaps as WARN and old evidence as STALE, with fixer/rerun disabled. Exit 0 from a checker or no-op is not successful monthly publication. Read `state`, `accepted`, `inputs_ready`, `full_coverage`, problems and warnings.

## Operator reconciliation and disabling

For FAILED_STOPPED, preserve the claim, backups and source receipts. Inspect the stage log, wire journal and `publication.jsonl`; reconcile any partial publication or later-writer conflict before proposing repair. There is no force/retry/reset CLI. Do not remove the attempt marker or acceptance receipt to induce hourly recollection. A new collection or model/cache replacement requires a separately bounded, explicitly authorized reconciliation.

To disable this one owned monthly job, without disturbing daily jobs:

```sh
launchctl bootout gui/501/com.arjundivecha.asado-monthly
```

Keep its plist disabled until code/config versions are consistent. The exact pre-worker sources, installed plist, status, dirty-file hashes and canonical-data fingerprints are retained in `/Users/arjundivecha/Documents/Codex/2026-10-13/task/monthly_worker_deployment/`. Restore those source/plist versions only if no later work changed them, then bootstrap the restored readiness-only plist if desired. Do not restore an old warehouse or NN output merely to revert this schedule. For a failed actual publication, use the run's verified backup/journal with all producer/NN locks; refuse any later-writer conflict. Preserve accepted receipts and recovery evidence throughout.

## Validation

Isolated tests cover duplicate/concurrent starts, missing prerequisites, bounded wire scope, quota exhaustion, month rollover, stale/missing inputs, stage/score failure, publication crash/rollback, changed canonical bytes and acceptance failure. A full offline replay using persisted source fixtures ran native builders and two existing-model NN sandboxes, preserved all 36 warehouse tables' original observations, matched October's published 34 scores/eight holdings, and journal-published only into task-local fixture roots. Production activation is verified by loaded launchctl arguments, a read-only November preflight and an October ACCEPTED_NOOP with unchanged warehouse/NN/model/quota fingerprints. No production provider collection is used as a deployment test.

## 2026-10-14 model reconciliation (v3_clean → v4_pit_slow_ffill)

T2 NN commit `a36b9e8` replaced the production model: slow macro inputs are now carried forward at their true publication lags instead of entering as zeros, and the 2026-02 annual nets were retrained. Arjun authorized the reconciliation on 2026-10-14. The factor set is now named by the `factor_set` key in both `config/monthly_worker.json` and `config/monthly_readiness.json` (no longer hard-coded in `monthly_readiness.py`, `monthly_worker.py` and `monthly_stage.py`). `factor_set_sha256`, the pinned NN and ASADO sources and the `validated_model_hashes` 2026-02 entry were re-pinned to the new bytes. October's re-issued publication (`production/runs/2026-10_20261014_143358`) was re-scored twice in isolated existing-models-only sandboxes; both matched the published contract exactly, and its `reconciliation_acceptance.json` was adopted as the October receipt. The superseded receipt is kept in `Data/monthly/accepted_superseded/`. Backups, the two sandboxes and hashes: `Data/monthly/reconcile_v4_20261014_171341/`. After the change, 71 tests passed, readiness reported ACCEPTED_WITH_WARNINGS with no problems, and a read-only November preflight passed (no files written). February 2027 still needs a separately validated model.

## 2026-10-18 model reconciliation (v4_pit_slow_ffill → v6d_prod) and local-currency Shiller PE

Arjun authorized on 2026-10-18 (T2 NN Issue 6, input hygiene). Four changes, no Bloomberg calls:

1. **Shiller PE in local terms.** `collect_t2_bloomberg.py` (`NO_OVERRIDE_SHEETS`), `monthly_collect.requests_for` and `monthly_stage.t2_workbook` now request and read `LONG_TERM_PRICE_EARNINGS_RATIO` without the USD override, like 10Yr Bond. The override had distorted Denmark/South Africa/Turkey (0.2–0.3×) and Germany/Italy/Netherlands (~1.18×) and returned nothing for seven markets. Securities and hit count are unchanged (0 new names). This matches the Global Data Mart's `t2_store.DEFAULT_LOCAL_SHEETS` ("make local the default everywhere", 2026-10-16).
2. **History repaired.** Because the worker appends only the new month to the existing workbook, the Shiller PE sheet history in `Data/work/t2/T2 Bloomberg Master.xlsx` was replaced with GDM's local-currency history (`Global Data Mart/sources/t2/data/render/T2 Bloomberg Master.xlsx`); the other 40 sheets were verified unchanged. The warehouse's historical `Shiller PE_CS/_TS` rows remain USD-based until the T2 layer is next rebuilt from the workbook (build_t2_master → t2_normalize → setup_duckdb); new months are local. **Do this rebuild before the February 2027 refit**, or that refit trains on mixed history.
3. **NN model v6d_prod** (T2 NN `rank_model/factor_set_v6d_prod.json`): local Shiller, Bloom Country Risk dropped (frozen for all 34 since 2025-09), stale tails blanked by `cell_masks` (Poland Shiller PE from 2020-08, Philippines Budget Def from 2024-01). 2026-02 nets retrained with the research seeds; production reproduces the research walk-forward to 7e-9 (`production/verify_reproduction.py`). Backtest +3.12%/yr pooled vs +3.32% for v4 (paired −0.20, t −0.30). v4 nets archived in `T2 NN/production/archive_v4_pit_slow_ffill_20261018/`.
4. **Per-month factor set.** New key `accepted_factor_set_sha256` in both configs: a month already published under an earlier model (2026-10, v4) is checked against the factor set it was issued with (`monthly_readiness.accepted_factor_set`). October was not re-issued; v6d takes effect with November.

October's accepted receipt was also reconciled: a 2026-10-15 re-run had rewritten the contract JSON (run_dir/timestamp/snapshot/commit) with a byte-identical scores parquet. The superseded receipt is `Data/monthly/accepted_superseded/2026-10_manifest_rewrite_superseded_20261018.json`. Backups, hashes and evidence: `Data/monthly/reconcile_v6_20261018_151707/`. After the change, 74 tests passed (71 + 3 new in `tests/test_monthly_v6_inputs.py`), readiness reported ACCEPTED_WITH_WARNINGS with no problems, a two-sandbox existing-models-only rehearsal matched exactly, and a read-only November preflight passed.

## 2026-12-01 pin reconciliation and November adoption

Arjun authorized on 2026-12-01 ("Fix these"). No Bloomberg calls, no scope, quota or model-allowlist change.

1. **Re-pinned 10 drifted sources** after reading each diff against its pinned commit: `monthly_readiness.json`, `monthly_collect.py`, `monthly_stage.py`, `monthly_worker.py`, `build_t2_master.py`, `collect_t2_bloomberg.py`, `collect_bloomberg.py`, T2 NN `run_monthly.py` (v1.6, equal-eight default from 2026-12), OpusBloomberg `bbg.py` and `budget_gate.py` (BQL-only additions; the refdata gate gains a BQL risk term). The last two are still uncommitted in OpusBloomberg, so editing or reverting them stops the worker again. Old and new hashes: `Data/monthly/reconcile_pins_20261201/repin_manifest.json`.
2. **November accepted.** Two isolated existing-models-only replays of the November snapshot reproduced the published contract exactly (score and weight difference 0.0). `adopt_manual_month.py` in the same directory applies every readiness gate to the month's own snapshot and excludes only the recorded stopped attempt; `attempts/2026-11.json` is untouched.
3. **December** is adopted the same way after the manual `nn_monthly --month 2026-12`: `venv/bin/python Data/monthly/reconcile_pins_20261201/adopt_manual_month.py --month 2026-12 --prior-state Data/monthly/reconcile_pins_20261201/backup/holdings.json --commit`. Until then January stops on "Previous trade month is not accepted".
4. **Known limit:** in staging the Advance Decline weekend-zero repair has no daily workbook, so an all-zero month-end (2027-01-31 is a Sunday) becomes NULL, not the last trading day's value. It also misses partly zero rows: 2026-11-30 had 15 of 34 countries at exactly zero. Not fixed.

Backups: `Data/monthly/reconcile_pins_20261201/backup/`. After the change 91 tests pass and a read-only 2026-12 preflight passes.
