# NN Genuine Multi-Start Hill Climb

Trial M_20261018_005. Historical verdict **DEAD at gate3**: no demonstrated improvement. Existing NN retained, no production changes.

## Matched Primary Results

September2014..September2026,145 months,34 countries.

| Book | Gross active %/yr | CAGR % | IR |
|---|---:|---:|---:|
| Annual hill-climb selector | 3.472014 | 9.977928 | 0.583517 |
| Existing NN | 3.963718 | 10.487499 | 0.650209 |

Selected-minus-NN -0.491704 percentage points/year; paired NWt=-1.044609;10000-rep circular12-month bootstrap95 [-1.530750,+0.263979]. Interval includes zero; no statistically established inferiority claim. One of11 complete calendar years positive. Two of3 matched30-net draws positive, but two of3 leave-one-draw-out comparisons negative.

## Search And Decision

256 broad-screen configurations; six iterative starts per year; all13 annual searches and78 paths complete. 338,513 successful cached net fits plus16 failed fits across7 unstable ReLU configurations; pilots/tests separately logged. 5,514 distinct configurations tested;186 accepted moves.77 no-improvement stops;2025 path3 was capped after7 moves,167 considered models because the next complete neighborhood would require196, exceeding192. This capped path is not a proven optimum.

Final90-net historical checks retained baseline in11 of13 years; challengers chosen2014 and2022. The primary book carries its own holdings continuously, including after switching back to baseline. This is not a single full-history best-config claim. Run finished2026-10-18 21:36PT, about8h16m after launch.

## Validation And Limits

314 automatic numeric checks and145 independent post-run audit checks passed, including all fit blobs/counts/epochs, all neighborhoods, steepest moves/stops, all finalists and bootstrap fallbacks, original basket engine, continuous primary portfolio, all draws, independent HAC and bootstrap. Browser checks and archive readback are recorded separately in completion.json. Preflight39 checks and full260-month90-net baseline replay also passed.

Current/revised inputs, prior factor screening, survivor universe, known research and index close-to-close marks prevent untouched-holdout or executable-alpha claims. Gross Sharpe 0.628, below the1.5 extra-diagnostic trigger. No costs/turnover gates; no new factors or paid compute. Forward timestamped confirmation not run and no promotion. All frozen training/source/input hashes unchanged. The independent auditor treats annual differences below1e-10 percentage points as numerical zero; saved experiment results and gates were not altered.

See report.html, summary.json, final_audit.json, numeric_validation.json, annual_choices.csv, monthly_portfolios.csv, holdings.csv and paths.csv. Full cache/neighborhood records remain under Data/work/experiments/nn_hillclimb_iterative.
