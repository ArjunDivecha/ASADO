# PREREG — "Days won": pack-relative win rate beyond margin as a country signal

**Written 2026-11-17, before any lockbox number has been computed or seen.**
Author: Claude (Fable 5.2) for Arjun Divecha. Request: a novel strategy built on
nonlinear relationships between country data.

## 1. Hypothesis

Two country markets can post the same one-year return against the pack and have
earned it in opposite ways: one by beating the other markets a little on most
days, the other by a handful of big days. Linear momentum sees no difference.

Limited-attention theory (Da, Gurun and Warachka 2014, "frog in the pan") says the
difference matters: strength that arrives in many small steps is under-noticed
and under-priced; strength that arrives in jumps is salient and fully priced, or
over-priced by investors who like lottery-shaped payoffs. Goyal, Jegadeesh and
Subrahmanyam (2025) find this is the best-supported explanation of momentum in
49 non-US stock markets. It has not been tested on country indices as a
pack-relative, margin-controlled statistic — not in the Quantpedia mirror, not
in the ASADO ledger, not in Investment Learnings, not in the T2 factor set
(which holds no sign-count, win-rate or skewness factor at all).

**Claim:** markets that won more days against the cross-country median than
their margin of victory explains outperform over the following month.

## 2. Signal (frozen)

At each month-end decision date D, for each of the 34 T2 buckets, over the 250
business days ending one business day before D (execution embargo):

- `WR` = share of traded days on which the market's USD total-return-index log
  return exceeded that day's cross-country median, minus 0.5.
- `RR` = sum of the market's daily returns in excess of that daily median.
- `WR_RES` = cross-sectional residual of rank(WR) on rank(RR) at D.

A day on which a market did not trade counts as neither a win nor a loss. A
market needs 200 traded days in the window. Code: `path_shape.py` (`build(250,"M")`).
Higher `WR_RES` is predicted to be better.

## 3. Windows

- Design (open, fully explored): decision dates 2001-01-31 to 2014-11-28.
- **Lockbox (untouched): decision dates 2014-12-31 to 2026-09-30**, target months
  January 2015 to October 2026, 142 months.

## 4. Primary test and verdict rule

Monthly Spearman rank IC of `WR_RES` against next-month USD return (decision-date
close to next month-end close, T2 total return index), all 34 buckets, lockbox.
Newey-West t with 3 lags.

| Gate | Requirement |
|---|---|
| G1 | mean IC > 0 and NW t ≥ 2.0 |
| G2 | equal-weight top-7 book beats the equal-weight 34 book (mean monthly excess > 0), gross |
| G3 | IC > 0 in each half of the lockbox |
| G4 | IC > 0 after removing emerging/developed group means from signal and return |
| G5 | top-7 beats equal weight when both are marked on the US-listed ETFs' total returns |

- **DEAD** if mean IC ≤ 0 or NW t < 1.0.
- **WATCH** if G1 to G5 all pass. WATCH is the house's "keep observing" tier, not a
  licence to trade.
- **WEAK** otherwise.

No cost or turnover penalty anywhere. One run. No re-specification after the run;
any follow-up is a new registered trial.

## 5. Registered secondary measurements (reported, no verdict weight)

`WR_RES` at N=120; `WR_RES` N=250 at a weekly decision with a 5-business-day
return; minus-skewness of pack-relative daily returns and `WR_RES` with skewness
ranked out (is this just the skewness premium of Zaremba and Nowak 2015?);
`CONSIST`, `JUMP`, plain 250-day return `R` and raw `WR`; and the
equity-currency sign concordance `AGREE_FX` (52 weekly blocks), raw and
EM/DM-neutral.

## 6. What the design window was used for — full disclosure of the search

Three idea families were explored on 2001-2014 only. Counting every feature at
every window and horizon that was printed, about 190 cells were looked at.

1. **Shock-type momentum** (`build_and_eval.py`): split trailing return by the joint
   sign of the country's stocks, currency and bond yield. My a-priori idea.
   **Nothing** — signs flip across lookbacks. Closed in design; not taken forward.
   By-product: equity-currency concordance `AGREE_FX` is positive at every lookback
   (IC 0.037 to 0.052) but is a persistent country trait (Brazil, Turkey, Taiwan
   high; Japan, Switzerland low) and its change carries nothing — a risk premium,
   not a signal. Carried only as a secondary.
2. **Frog-in-the-pan across the trade network** (`network_discreteness.py`): does
   catch-up to trade partners come from partners that moved continuously rather
   than in jumps? **No** — continuous 0.0167 vs jumpy 0.0136 at the weekly horizon,
   no difference. Closed. By-product: the linear trade gap (IC 0.016) is about the
   size of plain own-reversal (0.018) in 2001-2014.
3. **Path shape of the country's own relative return** (`path_shape.py`): this
   pre-registration. Design evidence for the frozen spec: IC +0.045 (t 3.1), +0.050
   in 2001-07 and +0.040 in 2008-14, 64% of months positive; top-7 12.4%/yr vs
   equal weight 8.9% vs bottom-7 4.4%; ETF-marked 2004-2014 top-7 11.5% vs 8.9%.
   It is not a fixed country trait (12-month rank autocorrelation 0.10) and is
   uncorrelated with the 250-day return by construction. Plain skewness had the
   same sign but only in 2001-07; with skewness ranked out the signal kept IC
   +0.030 in both halves. Weak spot seen in design: EM/DM-neutral IC falls to
   +0.023 (t 1.6), and developed markets alone show +0.009.

The spec was chosen on the design window. That is why the verdict rests only on
the lockbox.

## 7. My prior, written before the run

About one in four that it clears WATCH. The house hit-rate for design-window
winners is low, the EM/DM-neutral number was already marginal, and the 2015-2026
period has been hostile to anything correlated with emerging-market strength.

## 8. Code hashes (sha256) at registration

```
136d9d86a774e45c3fa7e8b0743bb6d4b36f5756ff66480e3966eb707d380bfd  build_and_eval.py
ba99bada422955f3cec4feb4fa8f2c3619ef7989dc4112b3466b593ba82d012b  network_discreteness.py
d5bfc68195ee2662ea5c1cbae7f60a35de67c4e282ae5c3d6217f9f02bd99c26  path_shape.py
ae32e58435baf3e6fff1dd911bae8698d4ae91ff8336aaabb994546c80f29885  lockbox_report.py
```

Run: `venv/bin/python experiments/2026_11_nonlinear_between_country/lockbox_report.py --window lockbox`
