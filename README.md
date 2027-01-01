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
