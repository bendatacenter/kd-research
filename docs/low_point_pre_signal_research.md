# Low-point pre-signal research framework

Status: research design only; not an executable bottom detector or trading rule.
Date: 2027-01-02

## 1. Objective

For every historical price trough that is later confirmed under a separately approved labeling rule, determine which technical-indicator changes were already observable before the trough. The purpose is to study early positioning signals, not to label a bottom from hindsight.

The exact price-wave / bottom definitions remain unapproved. Do not implement L/H, same-wave/different-wave, B/R, or any replacement swing algorithm from this document.

## 2. Data and timeframe rules

- Raw intraday source: native Fugle 15-minute candles only.
- Production 60-minute candles: aggregate from 15-minute candles, including the 13:30 closing-auction candle in the final 13:00 group.
- Daily candles: derive from 15-minute candles for this study.
- Keep the approved validation set unchanged: 2330, 2454, IX0001. The separately user-requested six-month 2049 history is an extended research archive, not a change to the three-instrument validation benchmark.
- Odd-lot data is excluded.
- Preserve source timestamps and raw precision; do not round before comparisons.

## 3. Two independent trough records

Do not assume the price trough and KD trough occur on the same candle.

A. Price-trough record (label supplied by an approved rule or manual review):
- instrument, timeframe, timestamp, date
- low price, candle open/high/low/close, volume
- labeling method, reviewer, confirmation timestamp
- prior and next candidate trough references, if available
- status: candidate / confirmed / rejected / pending

B. KD-trough record (detected independently for research, not a price-bottom label):
- timestamp and bar index
- K, D, J, RSV
- local K minimum and local D minimum timestamps separately
- K/D slopes and K-D spread
- KD cross state (golden/dead/no cross) and cross timestamp
- whether K or D is below 20, between 20 and 80, or above 80

Pair the two records by a separately documented time-distance / sequence review. Retain unmatched price troughs and unmatched KD troughs. Do not force a one-to-one match.

## 4. Pre-trough observation windows

For each confirmed price trough at time T, capture the latest fully completed bars at:
- T-10 bars
- T-5 bars
- T-3 bars
- T-1 bar
- T bar (trough candle; descriptive only, not an advance signal)

Create separate windows for 15m, derived 60m and derived daily. Bar counts are timeframe-specific and must never be mixed. If a requested prior bar is missing, store null and a missing-bar reason; do not forward-fill indicators.

The T-1 / T-3 / T-5 / T-10 feature rows must use only information available at or before those timestamps. The T candle is excluded from advance-warning evaluation.

## 5. Feature inventory

### KD (RSV 9, recursive K/D 3/3 currently provisional)
Record RSV, K, D, J, K-D spread, one-bar and multi-bar changes, direction, K/D cross state, bars since last cross, threshold zones (<20, 20-80, >80), and independent K and D trough/peak markers. Compare indicator values at the paired price and KD trough timestamps, not just same-bar values.

### MACD (12,26,9 currently provisional)
Record DIF, DEA, histogram (project convention: 2*(DIF-DEA)), one-bar histogram change, consecutive contraction/expansion count, DIF-DEA spread, cross state, and divergence candidates. Keep histogram convention explicit.

### Bollinger Bands (20, 2 currently provisional)
Record upper/middle/lower, band width and width change, close-to-middle and close-to-lower distances, normalized position within bands, intrabar low below lower band, close below lower band, and subsequent close back inside. Intrabar penetration and close confirmation are distinct events.

### Moving averages (SMA 5/10/20/60 currently provisional)
Record each MA, price-to-MA distance and percentage, MA slope, short/long MA spread, cross state, and whether price has reclaimed or lost an MA. These periods require chart-platform validation.

### Volume and price structure
Record volume, rolling median/mean volume, relative volume, volume change, price return, true range, gap, candle body/range, close location within the candle, and down-bar/up-bar volume context. Avoid assuming that a volume increase means accumulation.

### Optional indicators (not yet implemented/validated)
ATR and RSI can be added after a documented implementation and chart comparison. ATR: value, change, and normalized ATR/close. RSI: value, slope, threshold zone and independently identified RSI trough. Do not use optional indicators as required inputs until validated.

## 6. Event timing and anti-lookahead rules

- A feature is an advance signal only if its timestamp is strictly earlier than the price-trough timestamp.
- Do not use future-confirmed swing labels, later KD extrema, later rebound highs, or future candles in a pre-trough feature row.
- A local extremum may require later bars to confirm. Store its eventual confirmation time separately; it cannot be represented as known at its extremum timestamp.
- Report both event time and confirmation time.
- Do not backfill missing candles or use unfinished bars.
- Distinguish indicator state, indicator change, crossover, and divergence. They are different events.

## 7. Evaluation plan

For each feature and combination, measure:
- lead time in bars and elapsed clock time before T
- frequency among confirmed troughs
- false alerts in non-trough periods, once a negative-sample method is approved
- adverse excursion after the alert and before the trough
- rebound magnitude after T over fixed, separately specified horizons
- stability by timeframe, instrument and market regime

Use chronological train/test separation if a predictive model is later considered. Never randomly mix adjacent bars from the same episode across train and test. Report sample size and confidence intervals; do not infer predictive value from a handful of examples.

## 8. First implementation sequence

1. Verify the downloaded six-month CSV/Parquet files and retain the artifact checksum.
2. Create an indicator feature table with timestamp-aligned T-10/T-5/T-3/T-1/T observations, without detecting or defining price bottoms.
3. Add deterministic tests for window indexing, missing bars, timestamp alignment and no-lookahead guarantees.
4. Obtain/record the user's approved price-trough labeling rule before building a price-trough detector.
5. Compare indicator values against the user's charting platform before treating parameters as calibrated.

## 9. Current parameter caveat

KD 9/3/3, MACD 12/26/9, Bollinger 20/2 and SMA 5/10/20/60 are current project defaults only. They remain provisional until same-bar outputs are checked against the user's chart software. This document does not turn them into final trading thresholds.
