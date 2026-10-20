# Owner Decision And Downstream Integration - 2026-10-19

Arjun chose **existing NN forecasts plus calibrated-edge weighting**, not the
jointly retrained portfolio model. This is an allocation adoption under
uncertainty, not a new research pass or a change to either frozen experiment's
registered verdict. M_20261019_003's retained allocation is a secondary result;
its matched confidence interval includes zero. M_20261019_004's joint training
recipe underperformed its matched MSE-only control.

Authoritative implementation and detailed methodology:
`/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/docs/CALIBRATED_EDGE_ALLOCATION.md`.

Validation record:
`/Users/arjundivecha/Dropbox/AAA Backup/A Complete/T2 NN/docs/VALIDATION_CALIBRATED_EDGE_2026_10_19.md`.

Installed behavior: unchanged annual ninety-network MSE forecasts, member-wise
standardization before pooling, eight admissible names retained through rank
sixteen, monthly causal calibration and annual past-only scale/hurdle selection
by total return. The six fixed allocation candidates are not a model retraining
or a new hyperparameter search. Auto mode activates for trade month November
2026; actually issued October weights remain untouched.

Arjun separately approved the narrow Fuzzy compatibility patch. Its loader now
preserves declared historical NN funded weights instead of reconstructing all
months as equal eight. No blend parameters, exposure formulas or trading code
changed. NN owns the pure portfolio; Fuzzy owns combination and exposure.

Final implementation verification: 20 NN unit tests, 19 complete-reference
checks, 27 real saved-ninety-net monthly integration checks and 19 Fuzzy
compatibility/regression tests passed (85 total). All 176 archived monthly
weights and fifteen choices reproduced. Private August monthly replay matched
to 6.94e-17. September/November correctly refused the stale frozen test snapshot;
no gate bypass or live data collection. Ten original production-artifact hashes
matched afterward with no added protected files. No production DuckDB access,
ASADO pipeline change, live weight issue or order placement occurred.

Next operational step is the normal fresh November NN run after ASADO's monthly
update. Timestamped forward performance remains to be established. No frozen
study source, archived results, preregistration or ledger verdict was changed.
