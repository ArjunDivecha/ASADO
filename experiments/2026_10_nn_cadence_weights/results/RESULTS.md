# NN cadence, stopping metric and weights

Trial M_20261019_001. Historical verdict: **DEAD**.
Gate-clearing alternatives: none.
No forward confirmation or production adoption.

## Findings

- Monthly versus matched annual: +0.416pp/year; simultaneous95% CI [-5.114,5.946]. No established benefit.
- Rank-IC stopping versus soft stopping at monthly cadence: +0.213pp/year; not established.
- Warm versus fresh monthly fitting: -0.062pp/year; not established.
- Strong rank weights on original annual scores: active return 3.120% to 3.933%, tracking error 6.075% to 8.360%, IR 0.513 to 0.470; paired interval includes zero.
- Original annual versus matched annual differs in validation assignment and random seeds, not cadence. Its large return difference is a sensitivity warning, not evidence about refit frequency.

## Full matched history

February2005-September2026,260 months; eligibility32/33/34 follows frozen inception.

| Model / rule | Gross active %/yr | Gap vs canonical pp/yr | IR |
|---|---:|---:|---:|
| canonical_12m/equal8 | 3.120 | +0.000 | 0.513 |
| soft_12m/equal8 | 1.170 | -1.949 | 0.209 |
| soft_3m/equal8 | 2.619 | -0.500 | 0.399 |
| soft_1m/equal8 | 1.586 | -1.533 | 0.243 |
| rank_1m/equal8 | 1.799 | -1.320 | 0.276 |
| warm_1m/equal8 | 1.524 | -1.595 | 0.269 |

All40 books and77 paired comparisons are reported, including multiplicity-adjusted
intervals, in portfolio_summary.csv and contrasts.csv. Do not treat the highest
historical cell as a validated winner. Seeds, split membership and fitted models at
shared origins are controlled. Warm starts have a longer effective memory than60 months.

Full canonical baseline reproduced3.1195401358056496% with identical portfolio returns.
Independent post-run audit passed258 checks; preflight and browser evidence
are separate files. All72090 fits, complete90-member ensembles and warm parent hashes
are accounted for. Gross results only; turnover is diagnostic, not a penalty.

Known historical outcomes, revised data, prior factor screening, survivor universe and
index-close execution marks limit prospective and executable-alpha claims.

See report.html, annual.csv, eras.csv, draw_robustness.csv, rank_diagnostics.csv,
sensitivities.csv, holdings.csv and the registered PREREG.md / CLARIFICATIONS.md.
