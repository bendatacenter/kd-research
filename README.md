KD research for Taiwan stocks.
Step 1: confirm Fugle can download 15m/60m historical data

## 2330 benchmark (2027-01-02)

- Automated GitHub Actions benchmark: `scripts/benchmark_2330_storage.py`.
- Fetch window in the successful run: 2026-12-02 to 2027-01-01 (21 trading days returned).
- 15m: 399 rows; 19 bars on each of 21 trading days; 0 duplicate timestamps.
- Native 60m: 105 rows; 5 bars on each of 21 trading days; 0 duplicate timestamps.
- Aggregating 15m to 60m matched all 105 native 60m bars exactly for OHLCV.
- Derived daily bars: 21 rows.
- File sizes (single symbol, 21 sessions): 15m CSV 20,163 B / Parquet Zstandard 8,905 B; 60m CSV 5,398 B / Parquet Zstandard 5,743 B; daily CSV 890 B / Parquet Zstandard 4,942 B.
- Daily bars are small enough that Parquet metadata overhead exceeds CSV in this sample. Keep daily data derived/on-demand for now.
- Workflow runs weekdays at 15:00 Taiwan time and can also be started manually. Each run uploads a 30-day rolling benchmark artifact for 30 days.
- This is a measurement artifact, not yet a durable historical database. No volume unit is asserted here; confirm Fugle's unit definition before cross-source comparisons.

## Two-symbol validation and storage estimate (2027-01-02)

The next successful run expanded the same 30-calendar-day window to 2330 and 2454:

| Symbol | 15m rows | 60m rows | Daily rows | Duplicate timestamps | Native 60m vs 15m aggregation |
|---|---:|---:|---:|---:|---|
| 2330 | 399 | 105 | 21 | 0 | All 105 bars matched exactly on OHLCV |
| 2454 | 399 | 105 | 21 | 0 | All 105 bars matched exactly on OHLCV |

Both symbols had 19 15m bars and 5 native 60m bars on each of the 21 returned trading days.

Measured Parquet Zstandard sizes over 21 sessions:
- 2330: 15m 8,905 B; 60m 5,743 B.
- 2454: 15m 9,186 B; 60m 5,992 B.

A rough planning estimate using the two-symbol average and 250 sessions/year is about 178 KB per symbol-year for retaining both 15m and native 60m Parquet. At 2,000 symbols this is about 355 MB/year, or about 1.8 GB for five years. This is a planning estimate from only two symbols and one 21-session sample, not a guaranteed storage forecast. Daily bars are derived from 15m and are not included in the retained-data estimate.

## Taiwan Weighted Index (IX0001) timeframe validation (2027-01-02)

Source and API contract:
- Fugle Historical Candles endpoint: `/historical/candles/IX0001`.
- Fugle documents IX0001 as a supported index for daily and intraday candle queries. A single date-range request must be shorter than one year; intraday history is documented from 2023-05-23.
- Fugle documents index intraday `volume` as turnover amount, while index daily/weekly/monthly `volume` is share volume. These two volume fields must not be compared or summed as if they shared a unit.

Measured window: 2026-12-02 through 2027-01-01 (21 trading sessions returned).
- 15m: 399 rows; exactly 19 bars per session; 0 duplicate timestamps.
- Native 60m: 105 rows; exactly 5 bars per session; 0 duplicate timestamps.
- Native daily: 21 rows; 0 duplicate dates.
- All 105 native 60m bars matched aggregation of 15m bars exactly on OHLCV.
- All 21 native daily bars matched 15m-derived OHLC exactly.
- Daily volume was intentionally not compared with summed intraday volume because Fugle documents different units for index intraday and daily data.
- The 15m series includes a 13:30 closing-auction bar; the final native 60m candle starts at 13:00 and includes the final 15m bars. Observed counts match the expected 18+1 and 4+1 structure for this sample.

This validates Fugle's IX0001 source and timeframe consistency over the sampled 21 sessions. It does not yet constitute an independent exchange-feed comparison or a long-history test.


## Formal storage rule: 15m primary, 60m derived (2027-01-02)

**This is a fixed project rule, not an open design question.**

- Retain Fugle native 15m candles as the sole complete intraday source dataset.
- Generate production 60m candles by aggregating the retained 15m candles. Do not download and persist a second full-market native 60m dataset.
- Use Fugle native 60m only for periodic/sample quality validation against the derived 60m candles.
- Reasons: 60m is derivable from 15m; storing both duplicates data, increases historical API calls (one additional timeframe request per symbol), and adds storage overhead. Aggregation CPU cost is expected to be small compared with network/API and storage costs.
- Validation must compare exact candle-start timestamps and OHLCV, include unmatched timestamps on either side, and preserve the 13:30 closing-auction bar in the final 13:00 60m candle.
- This rule is based on the successful 21-session validation of the existing three instruments only: 2330, 2454, and IX0001. Do not add other instruments to this comparison unless the user explicitly changes the scope.
- Index volume units differ between intraday and daily data; never compare index intraday volume with daily volume.

## Extended native-60m vs 15m-derived-60m comparison (in progress)

- Scope is restricted to the same three instruments: 2330, 2454, IX0001. No additional symbols.
- The comparison window is extended from 30 to 90 calendar days to increase date coverage without expanding the instrument set.
- Matching uses an outer join on exact candle-start timestamps; report unmatched native candles, unmatched derived candles, and exact OHLCV field comparisons without rounding.
- Native 60m files generated by this validation workflow are temporary test artifacts only, not the production database design.


## 90-calendar-day native 60m vs 15m-derived comparison (2027-01-02)

The extended comparison completed successfully for the same three authorized instruments only (2330, 2454, IX0001), covering 2026-10-03 to 2027-01-01 (60 returned sessions).

- 2330: 1,140 15m rows and 300 native 60m rows; 300/300 timestamps paired; no unmatched rows; OHLCV all exactly equal.
- 2454: 1,140 15m rows and 300 native 60m rows; 300/300 timestamps paired; no unmatched rows; OHLCV all exactly equal.
- IX0001: 1,140 15m rows and 300 native 60m rows; 300/300 timestamps paired; no unmatched rows; OHLCV all exactly equal. Also 60/60 native daily dates matched 15m-derived daily OHLC exactly. Daily volume was not compared because index intraday and daily volume units differ.
- All three had zero duplicate timestamps in the compared 15m/60m series. IX0001 had exactly 19 15m and 5 60m bars in each of the 60 sessions.
- The two workflow runs were both successful: https://github.com/bendatacenter/kd-research/actions/runs/53169293038 and https://github.com/bendatacenter/kd-research/actions/runs/53169298066.

This confirms 90-calendar-day internal Fugle timeframe consistency for these three instruments only. It is not independent exchange-feed verification and does not prove all-market or full-history consistency.

See [PROJECT_STATUS.md](PROJECT_STATUS.md) for the consolidated fixed rules, architecture, known caveats and prioritized backlog.
