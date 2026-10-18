# Vet of PRD_ASADO_Autonomous_Research_Lab_v1_0

Vetted 2026-10-18 by Claude (Fable 5.1) against the live ASADO checkout, the rank-model
experiment, Investment Learnings, the loop ledgers and the T2 NN tree. The PRD was read in
full (26 sections, 36 acceptance tests). Sakana Fugu Ultra's independent adversarial vet is
appended when it lands.

> **Correction, 2026-10-18 (later the same day).** Two statements below were wrong. (1) Forward
> scoring does exist: the rank model was moved to production in `/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/`
> on 2026-10-08 and issues a hashed monthly contract via ASADO's monthly worker; what was missing was
> timing discipline and realized outcomes, now added as `rank_model/forward_record/forward_record.py`
> (October 2026 was issued 353 h after the month began, so November is the first countable month).
> (2) The production default is `v4_pit_slow_ffill` (234 factors, +3.32%/yr), not v3_clean. The corrected-input
> re-baseline (Issue 6, T2 NN commit aaf5641) left it unchanged: +3.34%/yr, paired +0.03 (t 0.04).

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


---

# Appendix: Sakana Fugu Ultra independent vet (2026-10-18, xhigh, web on, est. $5.93)

Verdict WEAK (high confidence): reject beyond M0. Full report follows.

**WEAK** (confidence: high) — Reject the implementation specification beyond M0. The governance concept is salvageable, but the plan assumes a viable causal dataset, a fair incumbent, an informative agent comparison, and an executable budget without demonstrating any of them. The staging does not earn its complexity because nearly all difficult infrastructure is front-loaded before one narrow end-to-end experiment proves useful.

**Most likely failure mode:** The single developer spends months on PIT reconstruction, cross-database provenance, sandboxing, journals, and governance adapters. When a pilot finally runs, ten heterogeneous candidates per arm on exhausted history produce noisy, confounded results that establish neither agent superiority nor credible incremental alpha.

## What this actually proposes
The PRD proposes a deterministic, sandboxed research runner around ASADO, followed by a bounded agent campaign, a three-arm comparison against fixed and randomized search, prospective shadow portfolios, and an optional later loop that improves the researcher itself.  
*(review mode: empirical_quant)*

## Strengths
- The B0/B1/B2 separation correctly prevents data repairs from being misrepresented as model alpha.
- Worker/evaluator separation, explicit evaluation-exposure records, and frozen prospective cohorts are the right conceptual controls.

## Blocking issues
- **The causal data substrate is an unproven dependency, not a milestone detail** (blocker) — Sections 9 and M1 treat B1 as a buildable baseline, but the August repository audits show that historical knowability is missing at source level: no universal availability timestamp, blank publication-lag/revision/vintage metadata, latest-vintage macro histories, future-aware T2 cleaning, return labels in feature views, and current graph weights mixed with PIT surfaces. Hashing exports cannot repair those semantics. The existing snapshot helper also exports one database at a time into a same-day directory with row counts but no content hashes or shared build identity. M0 must produce a variable-by-source-by-transform allowlist, surviving feature/month/market counts, and a realizable coherence contract. Until then, B1—and every historical candidate comparison—does not exist. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/main/ASADO_LEAKAGE_AUDIT.md))
- **Changing to B1 invalidates the incumbent comparison** (blocker) — Section 9.1 proposes running the adopted MLP unchanged on B1. That is not a fair baseline if causal admission materially changes the feature count, missingness, or distributions. The existing study found that the network's edge over ridge failed its design holdout; the final buffered comparison was only +1.16 percentage points annually versus ridge with t = 1.07. The MLP is therefore an operational incumbent, not a scientifically established baseline. Candidate search must not begin until a symmetric, preregistered tuning protocol and permanent equal-weight, ridge, and MLP comparators are frozen on B1. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/README.md))
- **The three-arm pilot cannot identify agent value** (blocker) — M5 allows at most ten candidates per arm across heterogeneous mechanism families. Those are correlated experiments on one market history, not independent research tasks. The fixed queue is not an adaptive human-research baseline, while random search and the agent do not have a demonstrably identical action grammar. There are no repeated campaign seeds, primary scalar utility, superiority margin, power calculation, or arm-level acceptance threshold. Benchmarks that credibly compare research agents use numerous distinct verifier-scored tasks, held-out outcomes, fixed budgets, and repeated runs; Apple exposes 37 tasks, while AIDE² evaluates across multiple external task suites and seeds. This pilot cannot establish that the agent earns its complexity. ([github.com](https://github.com/apple-aiml-research/ml-rsi-inference-bench?utm_source=openai))
- **Release A front-loads enterprise infrastructure into a single-developer repo** (blocker) — Release A requires data admission, cross-database snapshots, a generic candidate registry, custom state machine and journal, outbox synchronization, sandboxing, authenticated result custody, governance adapters, replay, and reporting before one autonomous hypothesis is tested. The repository itself describes ASADO as a personal project with no packaging or API stability. This is not a small trusted runner; it is a research platform rewrite. V1 should be one narrow causal dataset, one offline evaluator, one specification-mode candidate, and manual execution. Patch mode, generic workflow infrastructure, signing, and meta-loop extension points have not earned implementation. ([github.com](https://github.com/ArjunDivecha/ASADO))
- **The campaign budget is not executable under its stated worst case** (blocker) — One full Stage 3 candidate implies roughly 22 folds × 30 networks × 3 draws = 1,980 fits. Thirty candidates would imply 59,400 fits. Even an unrealistically favorable linear extrapolation from the repository's reported 2,450 networks in 7.8 minutes on 14 cores gives about 7.4 hours on six threads before data loading, controls, retries, sandbox startup, evaluation, and reporting—already beyond the six-hour campaign ceiling. Early elimination may save the design, but the PRD specifies no numeric Stage 2 or Stage 3 survivor cap, so the hard ceiling cannot currently be guaranteed. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/README.md))

## Major issues
- **The historical screen remains data-mined despite honest logging** (major) — The experiment history already includes feature screening, a 2,450-network hill climb, architecture and objective searches, buffer selection, window tests, blends, auxiliary losses, and reuse of a design holdout. A new ledger cannot reconstruct that denominator. A t-statistic near two plus positive outcomes across seed draws is therefore a descriptive ranking heuristic, not corrected discovery evidence. Selection-bias methods explicitly depend on the number and distribution of trials. Historical outputs should be labelled TRIAGE_ONLY and must not support language such as credible incremental evidence. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/README.md))
- **The three-draw rule has no defined estimand or error rate** (major) — The three draws differ by training seed but reuse the same months, returns, universe, features, and portfolio rule. Requiring all three improvements to be positive is an uncalibrated seed-stability ritual, not three replications. The estimand is undefined: a particular frozen 30-network package, a pooled 90-network package, or expected performance of a stochastic training procedure. Fix seeds before evaluation for a package estimand, or explicitly model training variance separately from time-series uncertainty for a procedure estimand. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/default_model.py))
- **Research-process success is undefined and unattributable** (major) — Sections 4.3 and 14.3 provide no baseline measurement of the current manual ASADO process, operational definition of a useful experiment, primary utility function, minimum improvement, or acceptance threshold. Because all three arms use the new runner, the design also cannot separate runner benefits from research-policy benefits. The first claimed product—a better research process—therefore has no falsifiable acceptance test.
- **The prospective protocol records outcomes but does not define a decision** (major) — Release C specifies reviews every six predictions but no minimum detectable effect, maximum observation horizon, sequential-testing rule, futility boundary, or adoption criterion. The existing study reports an annualized standard error around 1.3 percentage points over approximately 260 months; the variance of candidate-minus-baseline returns may differ, but it must be estimated before promising decision value. Without a prospective decision design, favorable and unfavorable paths can both be interpreted indefinitely. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/README.md))
- **The acceptance suite promises semantic detection it cannot test** (major) — AT-06 and AT-19 imply reliable detection of renamed or derived leakage and embedded answer tables in patch-mode code. Lineage rules can catch known aliases and OS isolation can deny target access, but unrestricted Python can obfuscate constants or encode historical answers in ways that static review cannot generally recognize. AT-25 and AT-26 are also statistical claims without generator parameters, effect sizes, seed counts, required recovery probability, or false-positive limits. These are aspirations, not executable acceptance tests.
- **Independent reproduction is likely to reproduce the same bug** (major) — M5 requires independent reproduction but never defines independence. Re-running the same evaluator, target builder, and basket code in a fresh process tests determinism, not correctness; a shared date-alignment or return-construction bug will reproduce perfectly. Critical portfolio and target semantics need a second implementation or a frozen golden dataset independently calculated from raw indices, plus an external or explicitly separate reviewer.
- **Survivorship is disclosed but not mitigated** (major) — The configured modern universe is retrospectively fixed. That does not automatically invalidate a paired candidate-minus-B1 comparison when both use identical sleeves, but it compromises absolute excess versus equal weight and any general claim about country-market selection. The repository audit explicitly identifies this limitation, and FactorBench likewise warns that static universes leave survivorship and capacity unmodeled. Either reconstruct historical membership or restrict every claim to the configured surviving sleeves. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/main/ASADO_LEAKAGE_AUDIT.md))
- **Promotion can select a strategy that still loses to the benchmark** (major) — Section 11.6 requires positive candidate-minus-B1 excess but does not require positive candidate excess versus the eligible-universe benchmark. If causal cleanup makes B1 negative, a less-negative strategy can become HISTORICAL_CANDIDATE while still losing to equal weight. Separately, gross predictiveness does not define an investable improvement; FactorBench finds that method ordering changes between raw predictiveness and after-cost portfolio outcomes. Require positive absolute excess for the investment label and a separate CAPITAL_READY assessment, even if costs remain outside the research verdict. ([arxiv.org](https://arxiv.org/abs/2610.06947))
- **Human governance is the hidden capacity bottleneck** (major) — Every family requires five-source graveyard review, data-contract inspection, governance admission, implementation review, controls, reproduction, reporting, and possibly patch security review. Finalists add restricted review and owner approval. Human time is merely reported, with no reviewer-hour cap, patch-candidate limit, or service-level assumption. In a single-developer repository, this governance burden can exceed model execution and destroy the proposed efficiency gain.

## Minor issues
- **The snapshot property is mislabeled as immutability** (minor) — A content hash and atomic finalization make a normal local or synchronized directory tamper-evident, not immutable. The current helper can overwrite same-day files and contains no hashes. Use the term immutable only if permissions, snapshots, or write-once retention actually prevent modification; otherwise specify tamper evidence and retention separately. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/main/scripts/snapshot_for_experiment.py))
- **Cloud model identity is weaker than the version contract assumes** (minor) — Provider/model/version identifiers do not guarantee stable cloud behavior. Reproducibility records should include full prompts and context hashes, sampling parameters, tool inputs, raw responses, request identifiers, and canary-task results. Otherwise a silent provider-side change can alter the researcher under the same nominal ID.
- **The meta-loop is still contaminating v1 scope** (minor) — M7 occupies substantial design, record, security, and benchmark surface while being explicitly optional. Keeping it in this PRD encourages premature abstractions in Releases A–C. Move it to a separate design document and prohibit extension work until the base runner has repeated operational use.
- **Result signing lacks a complete trust model** (minor) — Authenticated results may be useful against untrusted candidate code, but the document never defines who verifies the signature, where the key lives, rotation and recovery procedures, or why evaluator-owned storage permissions are insufficient. Do not implement signing until an actual administrative trust boundary is identified.

## Hidden assumptions
- **Enough variables and history will survive strict PIT admission to support a useful B1 model.** — why it matters: The adopted architecture, five-year training window, research cards, and historical comparison programme may all become irrelevant. | if wrong: B1 becomes a small, late-start dataset or a prospective-only collection plan.
- **The adopted MLP remains a fair incumbent after the feature universe and preprocessing change.** — why it matters: Apparent algorithmic improvement may merely expose baseline invalidation. | if wrong: Candidates are measured against a mis-tuned strawman rather than the best simple use of B1.
- **Ranking candidates on heavily inspected 2005–2026 history remains informative about prospective performance.** — why it matters: Better process hygiene would not produce better investment evidence. | if wrong: The lab efficiently selects the latest historical overfit for shadowing.
- **Ten candidates per arm provide enough information to compare research policies.** — why it matters: The central claim that the agent earns its complexity becomes untestable. | if wrong: Arm rankings will be driven by task mix, luck, and a few implementation failures.
- **Cheap stages will eliminate enough candidates to fit the campaign ceiling.** — why it matters: Both outcomes violate the stated supervisor contract. | if wrong: The campaign either violates its hard limit or quietly degrades the final statistical design.
- **Owner review, graveyard checks, security review, and independent reproduction are inexpensive and readily available.** — why it matters: The claimed autonomy and efficiency gains disappear. | if wrong: Human attention becomes the dominant bottleneck.
- **The main and loop databases expose compatible build identities or a defensible bounded-staleness relationship.** — why it matters: M1 conflicts with the promise not to modify production machinery. | if wrong: A coherent two-database snapshot requires upstream producer changes or cannot be constructed.
- **A local Mac environment can provide strong sandbox isolation without materially changing runtime or baseline behavior.** — why it matters: M3 blocks the entire autonomy layer. | if wrong: Patch mode is either unsafe or computationally incompatible with the campaign.
- **Incremental alpha is large enough to learn about within a useful prospective horizon.** — why it matters: The system accumulates operations rather than decision-useful evidence. | if wrong: Release C runs for years without resolving whether a challenger is better.
- **Provider and model identifiers uniquely determine cloud-agent behavior.** — why it matters: Arm comparisons and reruns cease to be reproducible. | if wrong: Silent backend changes alter the researcher without producing a declared version transition.

## Methodological soundness
- Data leakage and look-ahead: unresolved. The design names appropriate controls, but the latest public audits document direct label exposure, future-aware cleaning, missing availability metadata, vintage leakage, and non-PIT graph surfaces. No clean B1 has been demonstrated. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/main/ASADO_LEAKAGE_AUDIT.md))
- Overfitting and multiple comparisons: failed as an evidentiary claim. The true historical trial denominator is unknown and materially larger than the proposed campaign log; a t-statistic screen cannot restore consumed information. ([davidhbailey.com](https://www.davidhbailey.com/dhbpapers/deflated-sharpe.pdf))
- In-sample versus out-of-sample: the annual walk-forward predictions are out of sample relative to each fold's training data, but the architecture, features, buffer, windows, and promotion rules were selected using the same market history. Only the future timestamped stream is genuine research-selection OOS.
- Survivorship and selection effects: the fixed current universe and multiple U.S./China sleeves limit absolute-alpha and generalization claims. Paired model comparisons remain conditional on that selected universe. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/main/ASADO_LEAKAGE_AUDIT.md))
- Sample size and statistical power: the economic comparison has roughly 260 monthly observations and 22 annual refit folds, not thousands of independent country-month samples. Dependence and common global shocks reduce effective information further. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/README.md))
- Agent-comparison confounds: arm action spaces, adaptivity, task difficulty, implementation burden, and feedback differ. Candidate-level returns from one market history are not independent benchmark tasks.
- Seed handling: repeated neural seeds measure training instability, not independent economic evidence. The PRD partly acknowledges this but still embeds an uncalibrated all-three-positive rule in promotion. ([raw.githubusercontent.com](https://raw.githubusercontent.com/ArjunDivecha/ASADO/exp/NN/experiments/2026_10_rank_model/default_model.py))
- Over-claiming risk: HISTORICAL_CANDIDATE must remain a queueing label only. It cannot support validated-alpha, agent-superiority, or capital-readiness claims.
- Controls and calibration: shuffled labels, leaky sentinels, matched noise, and synthetic mechanisms are appropriate, but statistical acceptance requires prespecified effect sizes, repeated hidden seeds, power, and false-positive tolerances.
- Attribution: the B0/B1/B2 distinction is sound, but candidate attribution remains invalid until baseline retuning on B1 is handled symmetrically and frozen before candidate results exist.

## What is missing / unanswered
- Exactly which variables, markets, and months survive strict PIT admission today?
- What minimum B1 coverage makes historical modelling worthwhile rather than forcing a prospective-only programme?
- How will the MLP and ridge baselines be tuned symmetrically on B1 before candidate search begins?
- What single primary utility and acceptance threshold define research-process success?
- Will all comparison arms have the identical candidate grammar, mutation permissions, feedback, and implementation assistance?
- How many independent benchmark tasks and repeated campaign seeds are required by a power calculation?
- What fixed maximum number of candidates may enter Stage 2 and Stage 3?
- What minimum detectable prospective improvement, decision horizon, stopping rule, and futility rule will be used?
- Who performs the supposedly independent reproduction, and will they use independent code?
- Is the threat model accidental buggy code, actively malicious candidate code, or compromise of the owner account?
- How many owner or reviewer hours are permitted per campaign and per patch candidate?
- Can historical investable-universe membership be reconstructed, and if not, what claims are explicitly prohibited?
- Do the main and loop databases currently expose compatible build IDs or health manifests?
- What happens to the project if only a small fraction of the 238 inputs can be admitted causally?

## Prioritized recommendations
1. **Authorize M0 plus only a narrow B1/evaluator spike; explicitly withhold approval for M3–M7.** — The data substrate and integration facts determine whether the rest of the architecture has any purpose.
2. **Make the first M0 output a B1 feasibility table showing every surviving variable, first usable date, market coverage, vintage status, and transform status.** — This exposes whether the proposed historical research programme is viable before platform construction.
3. **Freeze a comparator suite consisting of equal weight, ridge, and the MLP, with a symmetric nested tuning budget on B1.** — A candidate must beat competent simple baselines rather than a potentially invalidated incumbent.
4. **Replace Release A with a specification-only thin slice using one authoritative dataset and one manual runner.** — This removes arbitrary-code sandboxing, signing, generic plugin infrastructure, and cross-database complexity until repeated use justifies them.
5. **Redesign the agent comparison around paired, independently generated tasks with identical action grammars, hidden outcomes, repeated seeds, and a preregistered primary utility.** — Candidate returns from one historical market sample cannot identify research-policy quality.
6. **Rename the historical gate to TRIAGE_ONLY and prohibit historical results from contributing to agent-superiority or validated-alpha claims.** — The historical selection denominator is irrecoverable; only prospective or genuinely disjoint evidence can validate promotion.
7. **Benchmark actual runtime and impose numerical survivor quotas before approving a campaign manifest.** — A hard six-hour ceiling requires deterministic limits, not an assumption that early stages will eliminate enough work.
8. **Specify statistical pass criteria for every synthetic and negative-control test, including effect size, number of hidden seeds, recovery probability, and false-positive rate.** — Without these, M3 acceptance remains subjective and non-reproducible.
9. **Build a small independent golden evaluator for target alignment, basket state, and returns.** — A second implementation or independently calculated fixture is required to detect shared semantic bugs.
10. **Define separate SIGNAL_RESEARCH and CAPITAL_READY outcomes, and require positive absolute excess for any investment-candidate label.** — A strategy can improve on a losing incumbent or have gross predictiveness without being an investment improvement.
11. **Measure the existing manual ASADO workflow before implementation and cap reviewer hours in every campaign.** — Otherwise the project cannot demonstrate process improvement and will treat scarce human attention as free.

---
*Provenance: web search used: True (10 search call(s) observed)*

> ⚠️ **Gated-domain note:** this document touches **finance/credit, healthcare**. Per Sakana's usage policy, treat the critique as decision-support requiring a qualified human in the loop — not advice.
