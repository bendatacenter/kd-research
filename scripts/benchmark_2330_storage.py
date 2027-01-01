import json
import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

API_KEY = os.environ.get("FUGLE_API_KEY")
if not API_KEY:
    raise RuntimeError("找不到 FUGLE_API_KEY，請檢查 GitHub Secrets")

SYMBOLS = ["2330", "2454"]
END_DATE = date.today()
START_DATE = END_DATE - timedelta(days=90)
OUT = Path("data/benchmark")
OUT.mkdir(parents=True, exist_ok=True)
HEADERS = {"X-API-KEY": API_KEY}

def fetch(symbol: str, timeframe: str) -> pd.DataFrame:
    url = f"https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/{symbol}"
    params = {
        "timeframe": timeframe,
        "from": START_DATE.isoformat(),
        "to": END_DATE.isoformat(),
        "fields": "open,high,low,close,volume",
        "sort": "asc",
    }
    response = requests.get(url, params=params, headers=HEADERS, timeout=60)
    if response.status_code != 200:
        raise RuntimeError(f"Fugle {symbol} {timeframe}m HTTP {response.status_code}: {response.text[:500]}")
    rows = response.json().get("data", [])
    if not rows:
        raise RuntimeError(f"Fugle {symbol} {timeframe}m 回傳空資料，日期 {START_DATE} 至 {END_DATE}")
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").reset_index(drop=True)
    if frame["date"].duplicated().any():
        raise RuntimeError(f"{symbol} {timeframe}m 存在重複時間戳")
    return frame

reports = {}
for symbol in SYMBOLS:
    m15 = fetch(symbol, "15")
    m60 = fetch(symbol, "60")

    # Each 60m candle is compared with the 15m bars in the same clock-hour.
    # The final 13:00 group includes the 13:30 closing-auction 15m bar.
    m15["hour_start"] = m15["date"].dt.floor("60min")
    agg = (
        m15.groupby("hour_start", as_index=False)
        .agg(open=("open", "first"), high=("high", "max"),
             low=("low", "min"), close=("close", "last"),
             volume=("volume", "sum"))
    )
    native = m60.rename(columns={"date": "hour_start"})
    merged = native.merge(agg, on="hour_start", how="outer", suffixes=("_60m", "_15m"), indicator=True)
    fields = ["open", "high", "low", "close", "volume"]
    paired = merged[merged["_merge"] == "both"]
    checks = {field: bool((paired[f"{field}_60m"] == paired[f"{field}_15m"]).all()) for field in fields}
    matched_rows = int((merged["_merge"] == "both").sum())
    unmatched_native = int((merged["_merge"] == "left_only").sum())
    unmatched_aggregate = int((merged["_merge"] == "right_only").sum())

    daily = (
        m15.assign(trade_date=m15["date"].dt.date)
        .groupby("trade_date", as_index=False)
        .agg(open=("open", "first"), high=("high", "max"),
             low=("low", "min"), close=("close", "last"),
             volume=("volume", "sum"), bars_15m=("date", "count"))
    )

    sizes = {}
    frames = {
        "15m": m15.drop(columns=["hour_start"]),
        "60m": m60,
        "daily_from_15m": daily,
    }
    for label, frame in frames.items():
        csv_path = OUT / f"{symbol}_{label}.csv"
        pq_path = OUT / f"{symbol}_{label}.parquet"
        frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
        frame.to_parquet(pq_path, index=False, compression="zstd")
        sizes[label] = {
            "rows": int(len(frame)),
            "csv_bytes": int(csv_path.stat().st_size),
            "parquet_zstd_bytes": int(pq_path.stat().st_size),
        }

    reports[symbol] = {
        "rows": {"15m": int(len(m15)), "60m": int(len(m60)), "daily_from_15m": int(len(daily))},
        "duplicate_timestamps": {"15m": int(m15["date"].duplicated().sum()), "60m": int(m60["date"].duplicated().sum())},
        "aggregation": {
            "matched_hourly_rows": matched_rows,
            "unmatched_native_60m": unmatched_native,
            "unmatched_15m_hour_groups": unmatched_aggregate,
            "field_exact_match": checks,
            "all_fields_exact_match": bool(all(checks.values()) and unmatched_native == 0 and unmatched_aggregate == 0),
            "comparison_method": "outer join on exact candle start timestamp; compare OHLCV without rounding",
        },
        "file_sizes": sizes,
        "daily_bar_sample": daily.tail(3).astype({"trade_date": str}).to_dict(orient="records"),
    }

report = {
    "start_date": START_DATE.isoformat(),
    "end_date": END_DATE.isoformat(),
    "symbols": reports,
    "note": "Volume values are retained as returned by Fugle; no unit conversion or cross-source unit claim is made.",
}
(OUT / "benchmark_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
failed = [symbol for symbol, result in reports.items() if not result["aggregation"]["all_fields_exact_match"]]
if failed:
    raise RuntimeError(f"15m 彙整與原生 60m 未完全吻合：{failed}")
