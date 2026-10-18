# Proposed Full NN Hill Climb

Design only, requested 2026-10-18 while Timestral covariate inference runs.
Read [DESIGN.md](DESIGN.md) for the complete proposed search and validation.

9,000 joint configurations of the existing MLP on the current234-factor v4
panel, four K8 buffers, nested annual selection, staged3/10/90-net fidelity,
bounded local refinement, incumbent fallback and forward validation gates.
Conservative total ceiling786,990 net fits including diagnostics and pilots.

No NN search has been registered, implemented or run, and production remains
unchanged. Exact grid, dates, counts and caching arithmetic were checked.
Before execution: freeze the design/source/input hashes, register the trial,
build/test in a dedicated worktree, reproduce the baseline and benchmark time.
