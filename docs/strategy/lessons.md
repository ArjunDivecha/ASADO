# Strategy Lessons Learned

## Strategy #1: PCA-Stacked-Cross-Section Regime Analogs — Why It Failed

**Date:** 2026-05-08  
**Verdict:** NO-GO  
**Go/No-Go memo:** [`analogs/v1/go_no_go.md`](analogs/v1/go_no_go.md)

### Bottom line

The PCA-analog methodology has structural problems that the no-go memo
correctly identified empirically without naming the underlying causes. The
infrastructure (PIT discipline, country returns, baselines) is reusable; the
worldstate → analog → aggregate → backtest pipeline is not.

### Three concrete methodological problems

#### Problem 1: The PCA is fundamentally misspecified

The flat vector is roughly 2,900-dimensional (median 86 PIT-safe `_CS`
variables × 34 countries) and the PCA is fit on at most ~257 prior
observations. That's n_samples ≪ n_features by a factor of 11×.

In this regime, PCA is mathematically well-defined but the principal axes are
dominated by sample-specific variance — they capture the directions of largest
spread *in the specific 257 observations available*, not generalizable
structure. The 80% variance target gets hit at ~14 components, but those 14
components encode "what made these 257 dates differ from each other" rather
than "what regimes look like."

This isn't a hyperparameter issue. You can't fix it by changing PCA target
variance or component cap. The fundamental problem is that you're trying to
extract structure from data where you have ~12 features per observation in
feature-space — and the features are themselves noisy z-scores of slow-moving
macro variables. Modern shrinkage covariance estimators (Ledoit-Wolf, GLASSO)
would help marginally; they don't solve the underlying problem that there isn't
enough information in 257 cross-sections to reliably identify a 30-d regime
manifold.

#### Problem 2: The basis becomes "sticky" — almost every recent decision matches to 2007–2013

Of 211 decisions, **155 (73%) have their top-1 analog from 2007–2013**.
Decisions made in 2024–2026 still match to 2007–2013 dates. The mean top-1
cosine similarity climbs from 0.66 in 2009 to 0.85+ from 2020 onward.

That's the opposite of what you'd want. Rising similarity over time means the
model has lost discriminating power — once the PCA basis is dominated by
GFC-era variance (which is the largest in the available window), the projection
of every future worldstate onto that basis converges toward "this looks vaguely
like 2007–2013," and almost everything finds a high-cosine match.

This explains the subperiod pattern in the no-go memo precisely: 2008–2012
worked because matching GFC-shaped dates to GFC-forward-returns is what the
system actually does. Everywhere else, the analog set is essentially random
with respect to the actual current regime.

#### Problem 3: The information coefficient is zero

The empirical test of "does the score predict forward returns" is the IC:

- **Overall Pearson IC: −0.030**
- **Median yearly IC: −0.001**
- **9 of 19 years positive** — coin-flip
- **2008–2010**: IC of +0.27, +0.15, +0.12 (the GFC win)
- **2020**: IC of −0.37 (COVID was an unprecedented regime; the analog
  framework actively hurt)
- **Most other years**: in the −0.10 to +0.10 range, pure noise

For context, a working factor model in academic literature has IC of 0.03–0.07
with statistical significance. The PCA-analog signal has no edge except in
dates structurally similar to its training period. The 9.42% annualized return
is the long-only-holding-7-EM-heavy-baskets baseline plus the 2008–2012 alpha
wearing off over time — not predictive content.

### What was genuinely good

- **PIT discipline is excellent.** No lookahead, vintage_safe filter on
  forecast variables, 12-month minimum lag, 8 passing automated tests.
- **Code quality is high.** Headers, determinism (seed=42), idempotency,
  separation of concerns across stages.
- **Infrastructure is reusable.** `country_returns_monthly`, the PIT audit, the
  equal-weight baseline computation are useful primitives for any
  country-rotation research.
- **The negative result is informative.** "We tried PCA-stacked-cross-section
  analog matching; here's exactly how and why it failed" is genuinely valuable
  institutional knowledge.

### Structurally sounder approaches for future work

In order of recommended priority for a T2-style country rotation context:

1. **Hand-engineered regime descriptors** instead of PCA-of-everything. Define
   5–10 named regime axes: VIX regime, USD strength regime, oil regime, US–EM
   growth differential, yield curve shape, EM credit spread regime, China
   credit impulse, real-rates regime. Each axis is an interpretable scalar with
   clear semantics. Distance is L2 in this 5–10d space, no PCA pathology, and
   the analog matches are explainable. This is also what AQR / GMO /
   Bridgewater regime models actually use in practice.

2. **Predict regime-conditional factor returns, not country alpha.** Country
   monthly returns are 90%+ idiosyncratic noise. Factor returns are smoother
   and more analogous across regimes. Then map factor exposures ×
   regime-conditional factor returns → country views. That's how regime-aware
   factor models actually compose.

3. **Longer horizon (3-month or 6-month forward).** Idiosyncratic noise
   averages out. The same data with a 6-month horizon would have a much better
   shot — though the underlying PCA pathology would still be present.

4. **Predictive country embeddings learned from forward returns** (a supervised
   approach). Not PCA over features, but a small neural network or even ridge
   regression trained to map current state → forward return ranking. Lets the
   model learn what's predictive rather than what's variance-explanatory.

## Inverse-state exposure overlays on positively-skewed books (settled 2026-07-13)
- **No-go:** scaling gross exposure inversely to ANY stress-state variable (cross-sectional dispersion, own realized vol) on the daily combiner LS book. Tested pre-registered in `experiments/2026_07_dispersion_throttle/` (PRD commit 8beeeea): dispersion throttle Sharpe delta -0.009 while monthly skew collapsed +2.99 -> +1.29; identical-shape vol-target control: skew -> +0.57. Same failure shape as the AA engine vol-conditioning rejection (2026-07-11, Investment Learnings AA.md) — now confirmed on two unrelated engine classes.
- **Mechanism:** these books earn their convexity IN the high-dispersion/high-vol episodes; an inverse-state overlay de-levers exactly those months — it sells cheap insurance the book already owns.
- **Boundary:** this settles inverse-state GROSS throttles on positively-skewed LS/momentum books. It does not speak to overlays on negatively-skewed books (e.g. carry), which remain untested in-house.

## Timestral zero-shot monthly country ranking (2026-10-18)
- **Failed challenger, not a universal model kill:** pre-registered methodology trial `M_20261018_001`, Timestral-123M median forecasts from expanding monthly return history, no covariates or fitting. On the fixed 34-country sample (2014-09 through 2026-09), equal-weight top-eight/rank-16-buffer gross active return was +1.63%/year versus +3.96% for the pooled v4 NN; paired gap -2.33 points/year, NW t=-1.05, 95% 12-month-block-bootstrap interval [-6.66,+1.69]. Failed gate 4: no demonstrated improvement; do not claim statistically proven inferiority.
- **Lesson:** near-nominal marginal interval coverage (80% interval covered 81.2%, 90% covered 91.1%) does not establish useful cross-country ranking or top-eight membership probabilities. Full 260-month supplement also lagged (+1.53% versus +3.32%). Prior NN pooled-return reproduction, future-outcome poisoning, independent HAC statistics, and portfolio accounting passed. Unknown pretraining overlap and index close-to-close research marks preclude a clean historical-alpha/executable-strategy claim. Evidence: `experiments/2026_10_timestral/results/RESULTS.md` and `report.html`.
- **Full-model follow-up:** user requested Timestral-209M, separately pre-registered `M_20261018_002`. Full 209,312,256-parameter float32 checkpoint, same ten frozen inputs and rules. Primary buffered active return +1.62%/year versus NN +3.96%, paired -2.34 points/year, NW t=-1.05, bootstrap interval [-6.73,+1.64]; failed gate 4. Unbuffered point estimate improved from 123M's +0.62% to +1.49%; full-history supplement improved from +1.53% to +2.23%, still below NN +3.32%. Size alone did not improve the primary buffered result. Not a universal kill, not statistically proven inferiority, and not an untouched holdout. Evidence: `experiments/2026_10_timestral_209/results/RESULTS.md`.
- **Full 960-configuration search:** user-authorized, pre-registered `M_20261018_003`; full 209M throughout, 60 inference settings x 4 scores x 4 buffers. Zero of 960 fixed candidates beat NN on the primary annual gross-active-return metric (2014-09 to 2026-09); hindsight best +3.58% versus NN +3.96%. Annual September selection on strictly prior 60 months, with continuously carried holdings, earned only +0.18%; selected-minus-NN -3.79 points/year, NW t=-1.61, bootstrap interval [-8.37,+0.56], failed gate 4. Best fixed candidate: context240/joint/vol12/symmetry-on/central-quantile-mean/M16. Familywise max-t p=0.942 across all960. The hindsight winner had almost the same CAGR as NN (10.51% vs10.49%), so the no-improvement finding is specific to the registered active-return metric and does not mean every risk metric worsened. Supplemental 2010-02 onward selector +2.00% versus NN +3.72%. Lesson: a richer inference grid and recent-winner selection did not yield reliable monthly ranking improvement here; this does not test covariates, local fine-tuning, other targets, or future live performance. Evidence: `experiments/2026_10_timestral_hillclimb/results/RESULTS.md` and full960-row `leaderboard_960.csv`.

- **All234-factor covariate follow-up:** user-requested `M_20261018_004`, full209M float32, each country conditioned on its own234 exact NN factors over60 prior months plus the current factor row already known at origin. Primary gross active return +1.59%/year versus NN+3.96% and matched independent/context60 return-only Timestral+1.64%; paired gap to NN -2.38 points/year, NW t=-1.27, bootstrap interval[-5.67,+1.14]. Failed improvement gate4, not statistically conclusive inferiority. Actual factor-row perturbations changed forecasts and future poisoning did not, so the covariate channel was genuinely used. Full260-month supplement +1.30% versus NN+3.32%; it improved the matched return-only point estimate(-0.17%) but still lagged NN. This tests zero-shot numeric conditioning, not local supervised fine-tuning, and does not kill other covariate designs. 82 validation checks; no production changes. Evidence: `experiments/2026_10_timestral_covariates/results/RESULTS.md`.

## Paper-book levels are never results (settled 2026-07-13, the "3-Sharpe incident")
- **Rule:** a portfolio number computed at lag 0 (signal "executed" at the close it was computed from), at a 1d hold, or at local index closes is a MEASUREMENT construct, not a strategy result. Reporting such a level without a lag/hold/venue decomposition is a reporting defect. The combiner book printed Sharpe 3.27 under lag-0/1d; the same book is 1.06 at lag-1/1d and 0.97 at lag-1/5d, with harness deflated Sharpe NEGATIVE (-0.10).
- **Mandatory check:** any experiment book must state its execution convention in the PRD (lag, hold, venue/clock); any gross Sharpe > 1.5 on index-space books triggers a lag/hold decomposition BEFORE results leave the session. The cost-law retraction (2026-07-13) removed transaction-cost GATES - it did not license ignoring execution physics (the clock, asynchronous closes, same-close execution).
- Incident record: experiments/2026_07_dispersion_throttle/results/RESULTS.md correction block; ledger ME_20260713_002 methodology_status.

## NN iterative retuning did not improve the retained baseline (2026-10-18)
- **M_20261018_005, DEAD at improvement gate3:** genuine multi-start steepest-ascent search,256-config broad screen,13 annual past-only selections,six starts/year,3/10/90-net fidelity. All234 economic inputs retained.5,514 distinct configurations,338,513 successful fits plus16 rejected numerical failures,186 accepted moves;77 paths stopped without improvement and one was budget-capped, not declared optimal.
- **Matched primary result:** September2014..September2026,145 months,34 countries,gross K8 continuous-own-holdings book: selected active3.472%/year versus frozen NN3.964%,paired gap-0.492 points/year,NWt=-1.045,10000-rep12-month-block bootstrap95[-1.531,+0.264]. Baseline retained11/13 years; challengers selected2014 and2022. One of11 full years positive; two of3 individual draws positive but two leave-one-draw-out comparisons negative. Failed improvement test, not statistically proven inferiority.
- **Scope:** this annual retuning/fallback procedure did not establish an improvement; it does not kill every fixed NN configuration or other tuning designs. Do not label the adaptive shortlist bootstrap a search-adjusted p-value. Revised/current-vintage inputs, prior factor screening, survivor universe and monthly index close-to-close marks limit historical claims; gross Sharpe0.628 is below the1.5 extra-lag/hold trigger. No costs/turnover gates, production changes or paid compute. Sources/data unchanged; all fits, neighborhoods, decisions and independent portfolio/statistical accounting audited. Evidence: `experiments/2026_10_nn_hillclimb/results/RESULTS.md`, `report.html`, `final_audit.json` and complete compressed search records.

## Controlled NN cadence, stopping and weighting (2026-10-19)
- **M_20261019_001, DEAD at improvement gate 3:** corrected v6d inputs, 72,090 successful fits, 40 fixed books and 77 simultaneous comparisons over February 2005-September 2026. Original annual control reproduced 3.120% gross active/year exactly in returns. Matched annual/quarterly/monthly soft-stopping books earned 1.170%/2.619%/1.586%; monthly-minus-matched-annual +0.416pp/year, simultaneous 95% interval [-5.114,+5.946]. Monthly rank stopping added +0.213pp and warm starts changed fresh-monthly performance by -0.062pp; neither established improvement. No simultaneous interval excluded zero; no alternative cleared the registered gate.
- **Lessons and boundary:** original annual strong rank weights raised active return 3.120% to 3.933%, but tracking error rose 6.075% to 8.360% and IR fell 0.513 to 0.470; its improvement interval includes zero. Original-versus-matched annual differed by 1.949pp despite identical cadence: changing validation assignments and random seeds is not a cadence effect. Compare schedules using shared fitted models, and do not attribute that baseline difference to frequency. Warm starts retain older information beyond the nominal 60-month window. These known historical, screened/revised-input, index-close results are not an untouched holdout or executable-alpha claim. No production change, cost gate or forward confirmation. Evidence: `experiments/2026_10_nn_cadence_weights/results/RESULTS.md`, `report.html`, `audit.json`, `browser_validation.json`, and `completion.json` (1,154 checks).
