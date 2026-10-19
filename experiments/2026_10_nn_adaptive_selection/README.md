# Choosing NN holdings without a fixed top eight

Research review, 2026-10-19. No new portfolio experiment, model training, trial registration, or production change was performed for this review.

## Conclusion

We have experimented with alternatives to equal-weight top eight, including other fixed basket sizes, rank weights, soft weights, and related Fuzzy construction rules. We have **not found a completed, controlled test on the current v6d NN in which calibrated score gaps determine the number of holdings without an embedded K**.

The best next research direction is a small set of **adaptive sparse weighting rules** on the existing NN forecasts: sparsemax, entmax, and a calibrated positive-edge threshold. Compare these with unrestricted softmax and the existing equal-eight and strong-rank-eight books. Then consider a small portfolio policy optimized directly for compound wealth.

The objective should be **gross ending wealth / CAGR**, not information ratio, turnover, drawdown, or return divided by risk. Historical evidence already gives concentration a reason to be tested: on the current model, strong rank weights earned 11.69% CAGR versus 11.10% for equal eight. That is suggestive, not established future superiority.

## 1. What we have actually tested

### Current v6d NN: directly comparable compound returns

Same canonical annual NN forecasts, same eligible countries, same 260 months, February 2005 through September 2026. These are gross research returns on the frozen index-return data, not a newly verified ETF execution record.

| Allocation | Holding rule | Gross CAGR | Ending value of $1 |
|---|---|---:|---:|
| Equal eight | Eight buffered holdings, 12.5% each | 11.10% | $9.78 |
| Mild rank weights | Same eight, modest rank tilt | 11.39% | $10.34 |
| Strong rank weights | Same eight, weights 8:7:6:5:4:3:2:1 | 11.69% | $10.98 |
| Broad sixteen | Fresh top sixteen, descending rank weights | 9.78% | $7.55 |
| Inverse-volatility sizing | Same eight, inverse square-root of lagged volatility | 10.92% | $9.44 |

Strong rank weighting added 0.596 percentage points of CAGR and about 12.29% more ending wealth than equal eight. This comparison changes allocation, not the model. Broad sixteen also changes the entry/exit convention, so its difference is not a pure basket-size effect.

I independently recomputed CAGR and terminal wealth from all 40 saved monthly portfolio series and reconciled each CAGR to the archived summary within 1e-9 percentage points. No forecasts or holdings were regenerated.

The completed study's registered improvement gate was based on **arithmetic active return**, and no alternative cleared its simultaneous-confidence gate. We must not relabel that as a CAGR test, transfer its confidence intervals to CAGR, or rewrite its recorded verdict. This review changes the proposed next objective, not the old experiment's results.

Evidence: [portfolio summary](/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_nn_cadence_weights/results/portfolio_summary.csv), [monthly returns](/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_nn_cadence_weights/results/monthly.csv), [registered design](/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_nn_cadence_weights/PREREG.md), [allocation code](/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_nn_cadence_weights/code/analysis.py:67).

### Older v4 NN: more alternatives, but still fixed breadth

The October 14 Issue 4 study tested K=6,8,10,12; buffers; rank and tier weights; score-softmax; inverse-volatility sizing; expiry; and momentum eviction. Its saved figures below are **annual arithmetic active return, not absolute CAGR**:

| Old v4 allocation | Gross arithmetic active return/year |
|---|---:|
| Equal eight baseline | 3.32% |
| Mild rank weights | 3.76% |
| Strong rank weights | 4.19% |
| Score-softmax within eight | 3.97% |
| Six holdings, exit buffer fourteen | 4.04% |
| Negative-momentum eviction | 1.99% |

These weighting arms still forced the holdings back to K. The old softmax and strong-rank arms also had an 18.75% position cap; they are not identical to today's uncapped strong-rank implementation. The study retained equal eight partly because alternatives did not improve IR while increasing tracking error, drawdown, and turnover. **That rationale is not decisive under the requested total-return-only objective.** It does not, however, establish that the alternatives win on compound wealth: the saved Issue 4 tables did not include CAGR or monthly portfolio returns.

Earlier October 7 experiments evaluated sigmoid soft-top-eight weights, spreading fractional weights over more than eight countries. But memberships still summed to eight and each weight was capped at 1/8. Those early random/blocked split results were not the current v6d chronological experiment. The recent full NN hill climb likewise kept K=8 equal-weight portfolios and varied the buffer, not cardinality.

Evidence: [old NN findings](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/rank_model/README.md:523), [old construction](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/rank_model/issue4_portfolio_sizing/run_issue4_experiments.py:225), [soft-top-K definition](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/rank_model/train_floor.py:113), [hill-climb specification](/Users/arjundivecha/Dropbox/AAA Backup/A Working/ASADO/experiments/2026_10_nn_hillclimb/PREREG_ITERATIVE.md:76).

### Related Fuzzy work: relevant, but not a substitute for an NN test

The October 4 Fuzzy country-mapping experiment did try variable-count intersections and mixing factor scores before applying a percentile taper. On its own 318-month matched window, its saved gross absolute CAGRs were:

| Old Fuzzy allocation | Gross CAGR |
|---|---:|
| Step Eight control | 13.55% |
| Hard top 10% within each factor | 15.15% |
| Fuzzy 10%-20% taper | 14.36% |
| Mix scores, then 15%-25% taper | 14.03% |
| Top five countries equal-weight | 15.14% |
| Top eight countries equal-weight | 13.59% |
| Intersection of at least two top-three factor bands | 11.95% |
| Intersection of at least two top-five factor bands | 13.04% |

Narrower expressions looked promising; intersection rules did not. Narrow-band portfolios reused factor weights trained for the original 15%-25% bands, an acknowledged mismatch. These are exploratory Fuzzy findings, not evidence that the current NN should hold five countries.

A separate 284-month Fuzzy mean-variance study had control CAGR 17.93%, versus 17.48% for the best positive-only MV variant and 17.49% for the best positive-plus-negative variant. Do not compare these levels with the 318-month table: the dates differ.

Older Fuzzy factor-allocation experiments also ran Kelly, softmax, exponentiated-gradient, AdaHedge, online Newton, Thompson, and universal-portfolio methods. Those were allocations to **factor portfolios**, not the NN's country scores. The Kelly implementation included concentration and trading-cost penalties, so it was not a clean pure-total-return test. Its `net_cagr_full` compounded active-return series, not absolute portfolio wealth. Those results cannot support a blanket rejection of a country-level growth-optimal allocator.

Evidence: [Fuzzy saved mapping workbook](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 Factor Timing Fuzzy/Experiments Deep Dive/Portfolio Construction/runs/20261004_172933/PC_variants_results.xlsx), [mapping conclusions](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/Investment Learnings/T2 Factor Timing Fuzzy Country Mapping Variants.md), [Fuzzy MV workbook](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 Factor Timing Fuzzy/Experiments Deep Dive/Portfolio Construction/runs/20261004_165946/PC_results.xlsx), [factor-allocation code](/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 Factor Timing Fuzzy/Experiments Return Ideas/run_all.py:442).

## 2. Define total return correctly

For the same starting capital and evaluation dates:

`ending_wealth = product_t(1 + portfolio_return_t)`

`CAGR = ending_wealth ** (12 / number_of_months) - 1`

Maximizing either is equivalent to maximizing the sum of log portfolio gross returns **on that realized path**. Compound actual portfolio returns, not portfolio-minus-benchmark returns. The benchmark remains a comparator, not the optimization target.

Expected arithmetic return is a different objective. With known expected returns, nonnegative weights summing to one, and no other constraint, maximizing `sum(weight_i * expected_return_i)` puts everything in the highest-expected-return asset, apart from ties. Diversifying an estimated-return portfolio therefore needs an explanation: forecast uncertainty or better expected compounding, not an unstated IR preference.

Log-growth is relevant because reinvestment is multiplicative. It is not the same as maximizing expected dollar wealth across hypothetical future paths, and it does not guarantee the highest realized finite-horizon return. This is the distinction established by [Kelly's original paper](https://www.kiv.zcu.cz/~vavra/zti/KELLY.PDF). For this review, the practical interpretation of the user's objective is realized gross ending wealth/CAGR, with the expected-log criterion a proposed way to learn an allocation policy.

No leverage, shorting, or cash-timing extension is assumed. Keep the current long-only fully-invested setting for a clean selection comparison. A cash threshold would be a separate timing experiment, not silently mixed into the first test.

## 3. Best candidate methods

### A. Sparsemax: strongest first candidate

Convert the NN scores into nonnegative weights summing to one:

`weight_i = max(score_i / temperature - threshold, 0)`

The algorithm solves the threshold so the weights sum to one. We never tell it to own eight countries. The number with positive weights is an output. Temperature controls concentration; it is selected from past data using compound return, not adjusted to target eight names.

Illustrative arithmetic, not a backtest, with temperature one:

| Score pattern | Scores | Sparsemax weights | Number held |
|---|---|---|---:|
| Two clear leaders | 1.40, 0.90, 0.20, -0.10, -0.40 | 75%, 25%, 0%, 0%, 0% | 2 |
| Similar opportunities | 0.64, 0.60, 0.56, 0.52, 0.48 | 28%, 24%, 20%, 16%, 12% | 5 |

Why it fits: explicit selection, adaptive count, one principal concentration parameter, and a simple audit trail explaining every zero weight. The risk to total return is that noisy score gaps can produce confident but wrong concentration.

The [original sparsemax paper](https://proceedings.mlr.press/v48/martins16.pdf) establishes simplex projection and exact zeros. It is NLP/classification research, not evidence that this allocation improves investment returns. Its use here is a proposed adaptation.

### B. Entmax: a companion sparse rule

Entmax bridges dense softmax and sparsemax. Fix the family parameter at 1.5 initially and choose only temperature. Weights can enter or leave zero smoothly through a quadratic positive-part mapping. This is not an attempt to minimize turnover; it tests a different mapping from forecast strength to invested capital.

For alpha=1.5, weights have the form `max(score_i/(2*temperature) - threshold, 0)**2`, with the threshold chosen to normalize them. No K is supplied. [Original entmax paper](https://aclanthology.org/P19-1146.pdf); [authors' implementation](https://github.com/deep-spin/entmax).

### C. Calibrated positive-edge threshold

Estimate the relationship between historical out-of-sample NN scores and subsequent returns using only outcomes already known at the decision date. Then use:

`weight_i proportional to max(predicted_excess_return_i - hurdle, 0)`

Countries below the hurdle get no money; those further above it get more. Cardinality varies. Initially use a linear positive part rather than searching many powers. The hurdle is a return-selection parameter, not a transaction-cost estimate.

This is intuitive but demands more from the forecasts: the existing MSE model targets excess return, yet score calibration and magnitude stability have not been demonstrated by rank diagnostics. If all predicted edges fail the hurdle, predeclare a fully invested fallback, such as the equal-weight eligible universe. A cash fallback changes the question and should be evaluated separately.

A nearby alternative selects countries whose calibrated forecasts lie within a fixed return margin of the best forecast. This avoids imposing a fixed count, but replaces K with a margin; it is not parameter-free. Treat it as a secondary threshold variant, not an unlimited new search family.

### D. Unrestricted softmax: an essential dense comparator

`weight_i = exp(score_i/temperature) / sum_j exp(score_j/temperature)`

Apply it across **all eligible countries**, not within an already selected top eight. Low temperature concentrates capital; high temperature approaches equal weights. It avoids an arbitrary cutoff, but every finite-score country gets positive weight: it changes effective concentration, not actual membership count. Dropping tiny positions introduces a new cutoff and must not be hidden.

This comparator answers an important question: does exact exclusion help, or is most of the gain available simply by putting much less money in weak forecasts? The older NN softmax-within-eight did not answer that.

### E. Small direct compound-growth policy: best second stage

Learn a few parameters that map NN scores, score gaps, and perhaps ensemble disagreement into weights. Optimize the resulting portfolio's past-only objective:

`sum_t log(1 + sum_i weight_i(score_t; parameters) * realized_return_i,t+1)`

No IR, turnover, drawdown, or volatility-target term is required. Start with a temperature or threshold policy, not another large network. Directly learning a 34-output allocator on a few hundred monthly outcomes increases the capacity to fit noise.

[Brandt, Santa-Clara and Valkanov](https://www.nber.org/system/files/working_papers/w10996/w10996.pdf) provide financial precedent for mapping characteristics directly to portfolio weights and optimizing portfolio utility. Their long-only extension can produce zeros, but their main empirical utility setting was not the proposed pure-CAGR NN-country test. The precedent supports the method class, not a forecast of our result.

An alternative is a scenario-based Kelly allocator, maximizing estimated expected log return over the simplex. It needs a credible joint return distribution, not just ranks or a covariance matrix. I would try the small policy first: it asks less of the available monthly sample.

## 4. Other ideas and why they are lower priority

| Idea | What it offers | Limitation for this objective |
|---|---|---|
| Ensemble winner voting | Weight by the fraction of nets selecting each country as best; variable support | Nets share data and architecture, so votes are not independent calibrated probabilities. Probability of winning ignores the size of gains/losses. Use as a diagnostic or small challenger, not the primary objective. |
| Largest score-gap / top-cluster selection | Stop before the largest separation in ordered forecasts | With 34 countries a single noisy gap can choose the book. No direct return objective; useful only as a bounded exploratory challenger. |
| Full-universe rank-power weights | Simple dense concentration without K | At a fixed universe size and fixed power, the ordered weights and effective breadth are constant. It ignores opportunity-gap strength. |
| Universal portfolios / online experts | Allocate capital across candidate portfolios using their past wealth | Cover's guarantee concerns asymptotic growth relative to the best constant-rebalanced portfolio, not finite-sample superiority to this NN. Likely a later allocation-of-rules question. |
| Confidence/FDR/conformal selection | Select forecasts meeting a statistical confidence rule | Error-rate control is not a total-return objective; return magnitudes and dependence still matter. |
| Risk parity / minimum variance / maximum IR | Different portfolio objectives | Do not prioritize these merely because their risk statistics improve. They would have to earn their place through higher compound wealth. |

[Cover's original universal-portfolios paper](https://isl.stanford.edu/~cover/papers/universal_portfolios.pdf) is the source for the online growth comparison; its asymptotic comparator is much narrower than a promise to beat an arbitrary changing strategy.

## 5. Critical implementation distinctions

1. **Ranks are not score gaps.** With a fixed universe and equally spaced rank inputs, fixed-temperature sparsemax produces the same number of positive weights every month. Changing the name of the operator would not make breadth adaptive.
2. **No K does not mean no tuning.** Temperature, hurdle, and scale choices replace K. Freeze a small candidate set and choose only on past information.
3. **Score scale matters.** Monotonic transformations leave top-eight rankings unchanged but can radically change weights. Compare a declared cross-sectional standardized-score version with a trailing, past-estimated scale version. Monthly standardization removes absolute dispersion; that may erase opportunity-strength information or remove nuisance model-scale drift. This is an empirical question.
4. **A position cap can conceal a breadth constraint.** A 12.5% cap forces at least eight positive positions in a fully invested portfolio. Do not sneak the old count back in through a cap. Any requested operational cap must be explicit.
5. **Ordinary L1 on these weights cannot create sparsity.** For nonnegative weights summing to one, `sum(abs(weights))` is always one. Adding that penalty changes nothing. Sparsemax is not this ineffective L1 construction.
6. **The existing model still has top-eight influence.** Although trained with MSE, its original early stopping uses soft-top-eight excess return. A first allocation-only study isolates construction; a later growth-stopping or direct-policy study can remove that remaining K dependence.
7. **More concentration is not automatically more return.** Forecast estimation error can lower ending wealth, even when the investor imposes no risk aversion. Calibration, matched controls, and genuinely chronological selection therefore still matter.

Counter-evidence supports the last point, not a return-risk preference. [Han, Yu and Mathew's research abstract](https://repository.eduhk.hk/en/publications/shrinkage-estimation-of-kelly-portfolios/) reports growth loss from estimated Kelly weights and improvements from shrinkage; only the abstract was available here. [Lamoureux and Zhang's full working paper](https://arxiv.org/pdf/2104.12975) documents overfitting and changing efficacy of characteristic-based policies, although its evaluation objective is power utility rather than our requested CAGR. [Gehrig, Sogner and Westerkamp's abstract](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=3081100) warns about ill-defined unconstrained CRRA policy optimization. That last problem is not automatically inherited by a bounded long-only log-growth problem with positive portfolio gross returns.

## 6. Proposed experiment, not yet launched

**First isolate allocation.** Freeze the current v6d canonical annual forecasts and current eligible-country schedule. Rebalance every month, as now. Do not combine a new allocation rule with a new model, input set, or cadence.

Primary challengers: sparsemax, entmax1.5, calibrated positive-edge weights, and unrestricted softmax. Equal-eight and strong-rank-eight are required controls. Include top-one and the equal-weight universe as simple endpoint diagnostics; they are not recommendations to invest in one name or every name. A fresh top-eight control separates the existing buffer from the new weighting mechanism.

**Select on actual compound return.** Use gross terminal wealth/CAGR as the primary selection and evaluation statistic. IR, turnover, and drawdown must not influence the objective, tie-breaker, or pass/fail gate. Record holding counts and effective holdings only to explain what the algorithm did.

**Chronology must include the allocator.** Any temperature, threshold, or calibration estimate must use earlier genuinely out-of-sample NN forecasts and already realized outcomes. Do not calibrate on the NN's in-sample predictions or fit a single best temperature on 2005-2026 and call it out of sample. A practical initial scheme is trailing 60 completed months for allocator calibration, with parameters selected annually and holdings formed monthly. Starting from the existing February 2005 forecast archive, that requires an initial calibration period and a common evaluation beginning around February 2010. Earlier years can be shown descriptively for pre-fixed rules, not backfilled using future calibration.

**Keep the search small.** Predeclare a modest temperature/hurdle grid and the two score-scaling conventions. Report all candidates and the stitched chronological policy, not only the hindsight best. The one chosen policy is an algorithm that can vary holdings each month, not thirteen unrelated hindsight winners.

**Measure uncertainty on the requested statistic.** Use paired month-block resampling of actual portfolio and control returns, recomputing terminal wealth/CAGR on each draw. Adjust the primary family comparisons for the planned search; distinguish intervals for fixed realized strategies from a full resampling of the selection procedure. Show three ensemble draws and leave-one-draw-out checks, plus predeclared eras, without selecting on the favorable era. These test repeatability of the return gain; they are not IR or drawdown hurdles.

Existing outcomes, inputs, and earlier research have already been examined. New chronological historical analysis can be useful, but it is not an untouched holdout. A genuine forward timestamped record remains the strongest confirmation. Frozen index close-to-close results also do not by themselves establish executable ETF performance.

**Only then change learning.** If allocation-only results justify it, compare original soft-top-eight stopping with compound-return stopping, or train a low-dimensional direct policy. The initial screen can reuse saved predictions and should avoid the expensive NN refits; runtime has not been benchmarked for this proposed study.

## 7. Research and verification record

- Local prior art: current cadence/weights archive, iterative hill-climb specification, old T2 NN Issue 4 and early soft-top-K studies, Fuzzy country construction and factor-allocation experiments, Investment Learnings INDEX and current listed research agenda, ASADO strategy lessons.
- Quantpedia mirror: synced 2026-10-12; 1,334 strategies. Two lexical searches returned ten displayed matches and zero existing own-screen verdicts among them. The closest catalog leads were adaptive portfolio allocation and committee portfolios, both UNSCREENED with no tracked Quantpedia OOS series. A catalog hit is not validation, and broad lexical matches were not used as performance evidence.
- Literature lanes: Exa academic/publication search, native web search, one Octen breadth search, original working papers, authors' implementation, and counter-evidence. Nine distinct source URLs were successfully fetched across the two research lanes, plus one failed institutional copy replaced by NBER. Main-source fetches stayed within the 15-source budget.
- Tool limitations: the skill's durable Workflow tool was unavailable; this was a manually orchestrated review with a separate local-history audit and literature lane, not the full automated cross-family verification panel. Parallel Turbo returned a DNS/network error. The local arXiv-corpus search failed with UnicodeDecodeError; arXiv papers were instead found through web search and read directly. No paid Ultra research was launched.
- Evidence depth: sparsemax, entmax, Kelly, Cover, PPP, and Lamoureux/Zhang were read from original-paper text; the Kelly-shrinkage and CRRA-pitfall citations are explicitly abstract-level. Official entmax code corroborates implementation, not independent financial returns. No published source proves these methods improve the ASADO NN.
- Current-study figures: all 40 archived CAGRs reconciled to their monthly returns. Older Fuzzy figures were read from existing workbook Summary sheets; old NN active-return figures were checked against its findings/code, not relabeled as CAGR.
- Final review: an independent scoped audit found no material formula, objective, chronology, or citation-entailment defect. Twelve local evidence links resolve, and both sparsemax arithmetic examples were checked. This is narrower than a full external-model verification panel.
- This review did not modify production, training data, caches, prior results, or ledgers. This document is a research recommendation, not a completed new backtest or an adoption verdict.

**Recommendation:** test sparsemax and entmax first, with softmax and a calibrated threshold alongside them, using the current forecasts and choosing strictly by gross compound wealth. The question is not "what number should replace eight?" It is "how much of the forecast advantage is credible enough to receive capital this month?"
