# RESULTS — "Days won" country signal (M_20261117_001)

**2026-11-17. Verdict by the registered rule: WATCH.** The ranking skill held out of
sample at the size it had in design. It is not a long-only strategy: the payoff is in
the names it tells you to avoid.

## The registered test (lockbox, return months 2015-01 to 2026-10, 142 months, one run)

| | Design 2001-2014 | Lockbox 2015-2026 |
|---|---|---|
| Mean monthly rank IC | +0.045 (t 3.1) | **+0.044 (t 2.6)** |
| Halves | +0.050 / +0.040 | +0.046 / +0.042 |
| EM/DM-neutral IC | +0.023 (t 1.6) | +0.046 (t 3.0) |
| IC marked on US-listed ETFs | +0.036 | +0.040 (t 2.6) |
| Top-7 minus equal weight, per year | +3.6% | **+0.5% (t 0.4)** |
| Bottom-7 CAGR vs equal weight CAGR | 4.4% vs 8.9% | 3.6% vs 7.2% |

All five gates pass (G2 and G5 only just: the top-7 book beat equal weight by 0.5%/yr
on indices and 0.6%/yr on ETFs). Top-minus-bottom 3.9%/yr (t 1.8).

Secondaries: 120-day window +0.031 (t 2.5); weekly decision +0.022 (t 3.2); with
skewness ranked out +0.037 (t 2.3) against +0.028 (t 1.6) for skewness alone, so it is
not just the skewness premium. The equity-currency concordance trait that looked good in
design (+0.052) went to -0.025 out of sample, as a risk premium would. JUMP died.

## Independent verification (verifier agent, scripts in `verify/`) — HOLDS WITH CAVEATS

- Reproduced exactly from scratch (panel equal to 3e-14). No look-ahead found; ending the
  signal 5, 21 or 63 business days earlier leaves IC at +0.046, +0.049, +0.042.
- Not a time-zone artefact: built from the US-listed ETFs' own daily returns and marked
  on ETFs, IC +0.047 (t 3.5), positive every year from 2015.
- Beats every circular shift of 6-60 months; within-date permutation p 0.002.
- **Fragile on the index build:** merging the three US buckets into one drops it to
  +0.027 (t 1.6) — the three correlated US series sit inside the daily median every
  market is measured against. Dropping 2020 and 2026 gives +0.021 (t 1.3). About 40% of
  the IC is a persistent country tilt; net of it +0.032 (t 2.0). The ETF build survives
  all three (US merged t 3.2; ex-2020/2026 t 3.0; net of tilt t 2.9) but was not
  pre-registered and was weak in 2005-2014 (+0.021, t 1.2).
- **One-sided:** bottom fifth lags equal weight 3.3%/yr (t -2.2); top fifth adds 0.5%.
- Built from 5-day returns it is weak (+0.020), which sits awkwardly with a pure
  slow-diffusion story; the information is in daily sign counts.

## What was closed in design (2001-2014 only, about 190 cells looked at)

1. Shock-type momentum (split return by joint sign of stocks, currency, bond yield): nothing.
2. Frog-in-the-pan across the trade network (continuous vs jumpy partners): no difference.

## Standing

WATCH. Not a licence to trade. The defensible next step is a new registered trial of the
ETF-built signal as an exclusion screen or as one new input to the Top-8 rank model, with
the US buckets merged in the pack median.

Files: `PREREG.md`, `results/report_lockbox.json`, `results/report_design.json`,
`results/backtest_report_20261117/backtest_report.html`, `verify/`.

## Addendum 2026-11-17 — one US market (S&P 500 only), full history. Owner-requested, NOT registered

`run_spx_only.py`: NASDAQ and US SmallCap removed from the universe and from the daily
median (32 markets). Same recipe otherwise.

| | 2001-2014 | 2015-2026 | Full |
|---|---|---|---|
| Rank IC | +0.045 (t 3.4) | **+0.024 (t 1.5)** | +0.035 (t 3.4) |
| Top-7 minus equal weight, per year | +4.0% | **-0.8%** | +1.8% (t 1.6) |
| Bottom-7 minus equal weight, per year | -2.5% | -1.9% (t -1.2) | -2.2% (t -2.0) |
| Top-7 CAGR / equal weight CAGR | 13.0% / 9.0% | 5.8% / 6.8% | 9.6% / 8.0% |

Marked on ETFs the top-7 book ties equal weight over 2004-2026 (7.6% each) and trails by
0.9%/yr from 2015. With the US counted once, the after-2015 evidence for the index-built
signal is no longer significant and the long-only book lost to equal weight. The
registered WATCH verdict stands by its own rule, but this is what it rested on. The only
version that survived the US fix in verification was the signal built from ETF daily
returns (t 3.2 with US merged), which is unregistered and was weak before 2015.

Report: `results/backtest_report_spx_only_20261117/backtest_report.html`.
