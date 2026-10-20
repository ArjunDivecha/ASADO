# Joint Calibrated-Edge NN Results

M_20261019_004: **DEAD**, died at registered Gate 3.

Matched February 2012–September 2026, 176 months.

| book                     |   months |   total_return_pct |   ending_wealth |   cagr_pct |   funded_names |   effective_names |
|:-------------------------|---------:|-------------------:|----------------:|-----------:|---------------:|------------------:|
| joint_rep0               |      176 |           160.434  |         2.60434 |    6.74389 |        6.57955 |           6.08272 |
| mse_rep0                 |      176 |           173.307  |         2.73307 |    7.0956  |        5.69318 |           5.12095 |
| joint_rep1               |      176 |           220.847  |         3.20847 |    8.27303 |        5.86364 |           5.39058 |
| mse_rep1                 |      176 |           274.023  |         3.74023 |    9.41107 |        6.09659 |           5.48787 |
| joint_rep2               |      176 |            72.2145 |         1.72215 |    3.7757  |        5.83523 |           5.42115 |
| mse_rep2                 |      176 |            94.5432 |         1.94543 |    4.64191 |        5.80114 |           5.38723 |
| normalized_equal8        |      176 |           314.126  |         4.14126 |   10.1735  |        8       |           8       |
| normalized_strong8       |      176 |           360.562  |         4.60562 |   10.9748  |        8       |           6.35294 |
| existing_calibrated_edge |      176 |           445.46   |         5.4546  |   12.2623  |        5.75568 |           4.92495 |
| existing_nn_equal8       |      176 |           357.136  |         4.57136 |   10.9183  |        8       |           8       |
| existing_nn_strong8      |      176 |           395.575  |         4.95575 |   11.5305  |        8       |           6.35294 |

All 45 outer ensemble fits, 270 joint candidates and 4050 MSE member trajectories completed. 4913 numeric/contract checks passed.

The new warm-up uses a chronological 48/12 split, full-batch training and MSE checkpoint selection rather than the existing NN schedule, random 53/7 split and portfolio-score checkpoint criterion. The entire production gap is not a joint-loss effect: compare joint training with its own matched MSE control, which it trails in all three repetitions in this run. This rejects this registered recipe, not every possible joint-training method.

Primary repetition fixed in advance; no selection across seeds. Training is the exact retained calibrated-edge portfolio conditional on logged causal OOF calibration state, with local gradients but no discrete-rank-boundary derivative. Original NN references preserve their original history. Historical research reuse, factor screening, current vintages and survivor/universe limitations remain. No costs, IR, turnover or drawdown objective; no production change or forward confirmation.
