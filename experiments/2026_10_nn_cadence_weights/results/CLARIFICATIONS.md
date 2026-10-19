# Implementation clarifications, before challenger results

2026-10-19, during canonical reproduction and before portfolio analysis:

The inverse-volatility rule requires12 prior observations, but the frozen panel has
newly entering countries. To retain the identical eight-name held set, a country with
fewer than12 prior returns receives the cross-sectional median volatility of countries
with at least12 prior returns at that date. All volatilities use only preceding returns.
This fixed missing-risk fallback is recorded before evaluating any challenger; it does
not change the registered comparison count, portfolios, gates or training code.

The full-history benchmark is the frozen panel's inception-aware eligible-country mean
(32, then33, then34 countries), already specified in PREREG.md. No inference is made
from the availability of future returns beyond that fixed inception schedule.
