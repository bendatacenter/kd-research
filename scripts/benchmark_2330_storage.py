import json
import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

API_KEY = os.environ.get("FUGLE_API_KEY")
if not API_KEY:
    raise RuntimeError("找不到 FUGLE_API_KEY，請檢查 GitHub Secrets")

SYMBOL = "2330"
END_DATE = date.today()
START_DATE = END_DATE - timedelta(days=30)
OUT = Path("data/benchmark")
OUT.mkdir(parents=True, exist_ok=True)

BASE = f"https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/{SYMBOL}"
HEADERS = {"X-API-KEY": API_KEY}

def fetch(timeframe: str) -> pd.DataFrame:
    params = {
        "timeframe": timeframe,
        "from": START_DATE.isoformat(),
        "to": END_DATE.isoformat(),
        "fields": "open,high,low,close,volume",
        "sort": "asc",
    }
    response = requests.get(BASE, params=params, headers=HEADERS, timeout=60)
    if response.status_code != 200:
        raise RuntimeError(f"Fugle {timeframe}m HTTP {response.status_code}: {response.text[:500]}")
    rows = response.json().get("data", [])
    if not rows:
        raise RuntimeError(f"Fugle {timeframe}m 回傳空資料，日期 {START_DATE} 至 {END_DATE}")
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").reset_index(drop=True)
    if frame["date"].duplicated().any():
        raise RuntimeError(f"{timeframe}m 存在重複時間戳")
    return frame

m15 = fetch("15")
m60 = fetch("60")

# 以每根 60m K 的時間戳作為區間起點；正常交易日最後一根 13:00 K
# 會納入 13:00、13:15 及 13:30 的 15m 資料。
m15["hour_start"] = m15["date"].dt.floor("60min")
agg = (
    m15.groupby("hour_start", as_index=False)
    .agg(open=("open", "first"), high=("high", "max"),
         low=("low", "min"), close=("close", "last"),
         volume=("volume", "sum"))
)
native = m60.rename(columns={"date": "hour_start"})
merged = native.merge(agg, on="hour_start", how="inner", suffixes=("_60m", "_15m"))
fields = ["open", "high", "low", "close", "volume"]
checks = {}
for field in fields:
    checks[field] = bool((merged[f"{field}_60m"] == merged[f"{field}_15m"]).all())
matched_rows = int(len(merged))
unmatched_native = int(len(native) - matched_rows)
unmatched_aggregate = int(len(agg) - matched_rows)

daily = (
    m15.assign(trade_date=m15["date"].dt.date)
    .groupby("trade_date", as_index=False)
    .agg(open=("open", "first"), high=("high", "max"),
         low=("low", "min"), close=("close", "last"),
         volume=("volume", "sum"), bars_15m=("date", "count"))
)

# Measure both CSV and Parquet sizes using the same columns and rows.
sizes = {}
for label, frame in [("15m", m15.drop(columns=["hour_start"])), ("60m", m60), ("daily_from_15m", daily)]:
    csv_path = OUT / f"2330_{label}.csv"
    pq_path = OUT / f"2330_{label}.parquet"
    frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
    frame.to_parquet(pq_path, index=False, compression="zstd")
    sizes[label] = {
        "rows": int(len(frame)),
        "csv_bytes": int(csv_path.stat().st_size),
        "parquet_zstd_bytes": int(pq_path.stat().st_size),
    }

report = {
    "symbol": SYMBOL,
    "start_date": START_DATE.isoformat(),
    "end_date": END_DATE.isoformat(),
    "timezone_note": "Fugle timestamps are retained as returned; confirm provider timezone semantics before cross-source joins.",
    "rows": {"15m": int(len(m15)), "60m": int(len(m60)), "daily_from_15m": int(len(daily))},
    "duplicate_timestamps": {"15m": int(m15["date"].duplicated().sum()), "60m": int(m60["date"].duplicated().sum())},
    "aggregation": {
        "matched_hourly_rows": matched_rows,
        "unmatched_native_60m": unmatched_native,
        "unmatched_15m_hour_groups": unmatched_aggregate,
        "field_exact_match": checks,
        "all_fields_exact_match": bool(all(checks.values()) and unmatched_native == 0 and unmatched_aggregate == 0),
    },
    "file_sizes": sizes,
    "daily_bar_sample": daily.tail(3).astype({"trade_date": str}).to_dict(orient="records"),
}
(OUT / "benchmark_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))
if not report["aggregation"]["all_fields_exact_match"]:
    raise RuntimeError("15m 彙整與 Fugle 原生 60m 未完全吻合；請檢查報告，不可忽略差異")
