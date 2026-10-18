# Vet of PRD_ASADO_Autonomous_Research_Lab_v1_0

Vetted 2026-10-18 by Claude (Fable 5.1) against the live ASADO checkout, the rank-model
experiment, Investment Learnings, the loop ledgers and the T2 NN tree. The PRD was read in
full (26 sections, 36 acceptance tests). Sakana Fugu Ultra's independent adversarial vet is
appended when it lands.

## Verdict

The scientific design is sound and unusually honest. The build plan is the wrong size and
the wrong order for this shop. The PRD misses the fact that the baseline's data has already
moved under it, overstates how expensive an experiment is by two orders of magnitude, and
puts the one piece of genuinely new evidence (the forward record) last instead of first.

Recommendation: adopt sections 9–12 (data contracts, measurement, exposure accounting) as
the standard every rank-model experiment follows from now on. Do not build M3–M5 (sandbox,
three-arm pilot) yet. Start the forward record this month, re-baseline on corrected data, and
revisit the autonomous search once there is a queue of admissible new-information sources
to feed it — today there are at most two.

## What the PRD gets right

- Three baselines (archived B0, admitted-data B1, prospective B2) and the rule that a
  candidate is compared with B1, never B0. This is exactly the trap the Shiller/REER
  corrections are about to spring.
- Exposure accounting: counting every look at history as consumed evidence, and refusing to
  call 2005–2026 a holdout. Consistent with the project's own lesson that single draws lie
  by 3%/yr.
- Separating "engineering success" and "research-process success" from "investment
  success", and stating the pilot may legitimately find no challenger.
- Preserving the gross-verdict rule, the graveyard gate and the fork gate.
- Correctly identifying that `scripts/harness/evaluate_signal.py` is a top-7 / long-short
  signal evaluator, not the top-8 buffered ranker (confirmed, lines 56–57), and that
  `scripts/snapshot_for_experiment.py` records row counts and a timestamp but no hashes
  (confirmed, lines 93–101).

## Factual errors and stale assumptions (the PRD read a 10-day-old snapshot)

1. **The baseline's inputs have already changed.** Since the close-out: Shiller PE
   (LONG_TERM_PRICE_EARNINGS_RATIO) was found corrupted by the FX=USD override — Denmark,
   South Africa, Turkey at 0.2–0.3× true, Germany/Italy/Netherlands ~1.18×, Hong Kong blank
   — and Arjun ruled on 2026-10-16 that it goes to local terms everywhere. The default
   factor set (`factor_set_v3_clean.json`) carries Shiller PE raw, _CS and _TS. Separately,
   Bloom Country Risk has been frozen for every country since 2025-09, Philippines Budget Def
   since 2021, Poland Shiller PE since 2020-05, all hidden by forward-fill, all in the
   default. So B1 ≠ B0 is already guaranteed before any candidate runs. The PRD treats
   this as a hypothetical; it is the first job.
2. **The T2 feed is moving.** The Global Data Mart is taking over the T2 Bloomberg pull;
   ASADO will read GDM's monthly render at a cutover tied to a monthly acceptance and a
   re-pin of `config/monthly_worker.json`. The PRD's "do not change collectors" rule is
   right, but its data-admission layer must be built against the GDM render, not the
   current collector output.
3. **The baseline lives in three places, one of them deleted.** The PRD cites the
   `ASADO-exp-NN` worktree. That worktree was removed in the 2026-10-10 disk cleanup; the
   experiment is merged to `main` under `experiments/2026_10_rank_model/` (code only —
   `results/` is gitignored). The run artifacts, including the three-draw default record
   `default_20261007_155223`, survive at
   `/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/rank_model/results/`. That tree
   also holds a run the PRD does not know about: `walk_20261014_143033_v4_pit_slow_ffill_s1000`,
   a point-in-time variant with its own factor set
   (`A Complete/T2 NN/rank_model/factor_set_v4_pit_slow_ffill.json`). Someone has already
   started B1. M0 must reconcile these copies before anything is "reproduced".
4. **Compute is mis-sized by ~100×.** The PRD budgets 6 CPU threads, 16 GB, a 6-hour
   campaign ceiling, CPU-first inside a container, one scored job at a time. The actual
   full walk-forward — 22 folds × 30 nets, 260 OOS months — ran in **49.7 s** on 14 workers
   on 2026-10-14 (`run.log`: "net jobs: 660 ... workers=14"). A three-draw comparison is
   under three minutes. The PRD's resource section is written for a problem this project
   does not have, and the house rule ("M4 Max, 128 GB, use MPS, never downscale") points
   the other way. Drop the CPU-first container requirement from the critical path.
5. **"Portfolio state resets at each fold" is a non-issue.** `hysteresis.build_baskets`
   carries `held` across every date in the OOS series; `walk_forward.py` applies it to the
   concatenated `predictions_oos`. AT-16 passes today. The PRD hedges correctly but spends
   a section on it.
6. **Forward paper trading does not exist.** No script, no launchd job, no timestamped
   basket for the rank model (the `asado-monthly` plist runs the T2 NN monthly, a different
   model). The PRD asks M0 to "verify status"; the answer is known: not started. This is the
   only source of new evidence the whole document admits exists, and it costs an afternoon.
7. **Vintage data is thinner than the cards assume, but not absent.** `Data/vintages/` has
   three monthly snapshots (2026_06..08). The loop DB has `weo_vintages` (17,339 rows, 37
   vintages, 2008-04 → 2026-10) and `graph_edge_vintages` (93,800 rows, 1997-12 → 2026-03,
   3 edge types). So Card A (forecast revisions) and Card B (peer propagation) have real
   historical vintages; Cards C/D/E do not need them. The PRD's "PROSPECTIVE_ONLY" fallback
   is right in principle but should not be the expected outcome for A and B.

## Graveyard check on the five research cards

| Card | Parent already in the record | Status of the parent |
|---|---|---|
| A. Dated forecast revisions | ECFC consensus-upgrade hypothesis (H_20260612_028 and its coverage-gated re-test); eco-surprise DEAD in ASADO; Economic Surprise Lab closed at 10/10 trials; IMF WEO forecast variables quarantined as future-dated | Open only via `weo_vintages` with release-vintage alignment; otherwise a rerun |
| B. Delayed peer propagation | `graph_trade_gap` (75 ledger rows), 21d trade-neighbour gap WEAK, 63d variant tested, bank-claims neighbour gap re-test, `network_spillover` methodology entry on post-2024 sign flip; cross-country attention tried 2026-10-07 (no gain) | WEAK with sign instability; the PRD's "diagnose instability first" is the right gate |
| C. Cross-asset disagreement | `SOV_CDS_SLOPE_Z252`, `sovereign_signals`, FX risk-reversal detector D10 re-test | Parents exist; the PRD's "fork condition" is correct and will likely close it |
| D. Compact trajectories | No direct parent; TS z-scores are already in the 238 | Admissible, lowest expected value (re-expression; close-out lesson 3) |
| E. Release age / staleness | Presence channels tested (`--no-presence`: within noise) | The stale-series finding above makes this timely, but as data hygiene, not alpha |

Net: two cards (A, B) are real new-information questions with data to test them. Three are
representation or re-expression work the close-out already priced at roughly zero. A lab
built to run five families twice over three arms will, on this queue, spend most of its
budget confirming lesson 3 of the close-out.

## Design points to push back on

- **The three-arm process comparison cannot be decisive at this scale.** Ten candidates per
  arm on one 260-month history, judged on "valid-reproducible completion rate" and "budget
  per useful experiment", will not separate a frontier LLM from a random config search with
  any confidence; the arms share the evaluator, the data and the researcher's own priors.
  Keep the idea for a later campaign; for the pilot run one arm and log everything.
- **Patch mode and the OS sandbox are premature.** In specification mode (the stated
  default) the candidate never executes arbitrary code, so the threat the container
  defends against does not exist. Build M3's sandbox only when patch mode is actually
  needed. This removes the heaviest and least ASADO-shaped milestone.
- **LoopPilot already is the supervisor.** `/A Working/Loop Pilot/runner.py` has protected
  files, modifiable-file lists, eval command, promotion gating, crash-safe state, snapshots,
  holdout scoring (`looppilot/holdout_eval.py`, `scoring.py`) and Telegram oversight. The
  PRD re-specifies most of this. M0 should decide reuse-vs-rebuild explicitly rather than
  leave "prefer LoopPilot where verified" as a soft preference.
- **$100 API cap is the wrong constraint.** Research reasoning here runs on flat-rate
  subscription CLIs (Claude Code, Codex, DeepSeek via OpenRouter). Replace the dollar cap
  with a trial/exposure cap, which is the budget the PRD itself says is easiest to
  overspend.
- **Universe framing.** Arjun's 2026-10-12 directive is to stop treating the 34-country
  ETF universe as the default frame. The PRD binds the whole lab to it. If the lab is
  worth building, the evaluator and data contracts should be universe-agnostic from the
  start (country ranker as the first task, not the only one), or this becomes another
  34-country artefact.
- **Single-developer load.** 26 sections, 8 milestones, 36 acceptance tests, signed result
  bundles, outbox/ack ledger publishing. Every one is defensible; together they are months
  of infrastructure before the first hypothesis, in a project whose owner reviews results
  personally. The honest cost line the PRD asks for ("user attention is part of process
  cost") applies to the PRD itself.

## What to do instead, in order

1. **Start B2 now.** Timestamp the default's October basket before November begins, from the
   current panel, with a one-page record (scores, basket, hash, time). No new infrastructure.
2. **Re-baseline (B1) on corrected inputs.** Local-currency Shiller PE via the GDM render;
   decide quarantine vs. keep for Bloom Country Risk, Philippines Budget Def, Poland
   Shiller PE; three draws; report B0 vs B1 as a data-contract change. Reconcile with the
   Oct-14 `v4_pit_slow_ffill` run. Under ten minutes of compute.
3. **Adopt the measurement and exposure contract (PRD §9–12) as the experiment template**,
   including hashed snapshot manifests (a ~50-line wrapper on `snapshot_for_experiment.py`)
   and a separate ranker evaluator. This is the part of the PRD worth building.
4. **Run Cards A and B by hand** under that contract, against the vintages that exist.
   Two experiments, each with its control. If either produces a HISTORICAL_CANDIDATE, the
   lab has a reason to exist; if neither does, the lab would have found the same thing
   more expensively.
5. **Then decide on autonomy**, with LoopPilot as the default runner and the three-arm
   comparison deferred to a second campaign.

## Files

- PRD under review:
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/PRD_ASADO_Autonomous_Research_Lab_v1_0.docx](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/ASADO/PRD_ASADO_Autonomous_Research_Lab_v1_0.docx)
- Rank-model close-out:
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_rank_model/CLOSEOUT.md](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/ASADO/experiments/2026_10_rank_model/CLOSEOUT.md)
- Surviving run artifacts (three-draw default, Oct-14 PIT variant):
  [/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/rank_model/results/](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Complete/T2%20NN/rank_model/results/)
- Basket rule (state carried across folds):
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_rank_model/hysteresis.py](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/ASADO/experiments/2026_10_rank_model/hysteresis.py)
- Signal harness (top-7 / long-short, not the ranker):
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/harness/evaluate_signal.py](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/ASADO/scripts/harness/evaluate_signal.py)
- Snapshot helper (no hashes):
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/scripts/snapshot_for_experiment.py](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/ASADO/scripts/snapshot_for_experiment.py)
- Stale-series audit (GDM):
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/Global Data Mart/sources/t2/data/stale_series_monthly.csv](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/Global%20Data%20Mart/sources/t2/data/stale_series_monthly.csv)
- LoopPilot runner:
  [/Users/arjundivecha/Dropbox/AAA Backup/A Working/Loop Pilot/README.md](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Working/Loop%20Pilot/README.md)
- Investment Learnings parent entries:
  [/Users/arjundivecha/Dropbox/AAA Backup/A Complete/Investment Learnings/Country Top-8 Rank Model.md](file:///Users/arjundivecha/Dropbox/AAA%20Backup/A%20Complete/Investment%20Learnings/Country%20Top-8%20Rank%20Model.md)
