import json
import os
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import requests

API_KEY = os.environ.get("FUGLE_API_KEY")
if not API_KEY:
    raise RuntimeError("找不到 FUGLE_API_KEY，請檢查 GitHub Secrets")

SYMBOL = "IX0001"  # 臺灣加權股價指數
END_DATE = date.today()
START_DATE = END_DATE - timedelta(days=90)
OUT = Path("data/index_benchmark")
OUT.mkdir(parents=True, exist_ok=True)
URL = f"https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/{SYMBOL}"
HEADERS = {"X-API-KEY": API_KEY}

def fetch(timeframe: str) -> pd.DataFrame:
    params = {
        "timeframe": timeframe,
        "from": START_DATE.isoformat(),
        "to": END_DATE.isoformat(),
        "fields": "open,high,low,close,volume",
        "sort": "asc",
    }
    response = requests.get(URL, params=params, headers=HEADERS, timeout=60)
    if response.status_code != 200:
        raise RuntimeError(
            f"Fugle {SYMBOL} timeframe={timeframe} HTTP {response.status_code}: "
            f"{response.text[:500]}"
        )
    rows = response.json().get("data", [])
    if not rows:
        raise RuntimeError(f"Fugle {SYMBOL} timeframe={timeframe} 回傳空資料")
    frame = pd.DataFrame(rows)
    frame["date"] = pd.to_datetime(frame["date"])
    frame = frame.sort_values("date").reset_index(drop=True)
    if frame["date"].duplicated().any():
        raise RuntimeError(f"{SYMBOL} timeframe={timeframe} 有重複時間戳")
    return frame

m15 = fetch("15")
m60 = fetch("60")
daily_native = fetch("D")

# Intraday 15m -> 60m aggregation. Keep index volume in provider-native units.
m15["hour_start"] = m15["date"].dt.floor("60min")
agg60 = (
    m15.groupby("hour_start", as_index=False)
    .agg(open=("open", "first"), high=("high", "max"),
         low=("low", "min"), close=("close", "last"),
         volume=("volume", "sum"), bars_15m=("date", "count"))
)
native60 = m60.rename(columns={"date": "hour_start"})
joined60 = native60.merge(agg60, on="hour_start", how="outer", suffixes=("_60m", "_15m"), indicator=True)
fields = ["open", "high", "low", "close", "volume"]
hour_checks = {
    field: bool(
        (joined60["_merge"] == "both").all()
        and (joined60[f"{field}_60m"] == joined60[f"{field}_15m"]).all()
    )
    for field in fields
}

# Compare daily OHLC with 15m-derived OHLC. Do NOT compare daily volume:
# Fugle documents index intraday volume as turnover amount and daily volume as shares.
m15["trade_date"] = m15["date"].dt.date
daily_from_15 = (
    m15.groupby("trade_date", as_index=False)
    .agg(open=("open", "first"), high=("high", "max"),
         low=("low", "min"), close=("close", "last"),
         intraday_volume_sum=("volume", "sum"), bars_15m=("date", "count"))
)
daily_native["trade_date"] = daily_native["date"].dt.date
daily_join = daily_native.merge(
    daily_from_15, on="trade_date", how="outer",
    suffixes=("_daily", "_from15"), indicator=True
)
daily_checks = {
    field: bool(
        (daily_join["_merge"] == "both").all()
        and (daily_join[f"{field}_daily"] == daily_join[f"{field}_from15"]).all()
    )
    for field in ["open", "high", "low", "close"]
}

# Session bar-count distribution helps verify the 18+1 / 4+1 expectation,
# without assuming every index session must have the same number of bars.
counts15 = m15.groupby(m15["date"].dt.date).size()
counts60 = m60.groupby(m60["date"].dt.date).size()

for name, frame in [("15m", m15.drop(columns=["hour_start", "trade_date"], errors="ignore")),
                    ("60m", m60), ("daily_native", daily_native)]:
    frame.to_csv(OUT / f"{SYMBOL}_{name}.csv", index=False, encoding="utf-8-sig")
    frame.to_parquet(OUT / f"{SYMBOL}_{name}.parquet", index=False, compression="zstd")

report = {
    "symbol": SYMBOL,
    "description": "臺灣加權股價指數",
    "date_range": {"from": START_DATE.isoformat(), "to": END_DATE.isoformat()},
    "rows": {"15m": int(len(m15)), "60m": int(len(m60)), "daily_native": int(len(daily_native))},
    "duplicate_timestamps": {
        "15m": int(m15["date"].duplicated().sum()),
        "60m": int(m60["date"].duplicated().sum()),
        "daily": int(daily_native["date"].duplicated().sum()),
    },
    "bars_per_session": {
        "15m_distribution": {str(k): int(v) for k, v in counts15.value_counts().sort_index().items()},
        "60m_distribution": {str(k): int(v) for k, v in counts60.value_counts().sort_index().items()},
        "15m_min_max": [int(counts15.min()), int(counts15.max())],
        "60m_min_max": [int(counts60.min()), int(counts60.max())],
    },
    "native_60m_vs_15m_aggregation": {
        "matched_rows": int((joined60["_merge"] == "both").sum()),
        "left_only": int((joined60["_merge"] == "left_only").sum()),
        "right_only": int((joined60["_merge"] == "right_only").sum()),
        "exact_field_match": hour_checks,
        "all_exact": bool(all(hour_checks.values())),
        "comparison_method": "outer join on exact candle start timestamp; compare OHLCV without rounding",
    },
    "native_daily_vs_15m_aggregation": {
        "matched_days": int((daily_join["_merge"] == "both").sum()),
        "daily_only": int((daily_join["_merge"] == "left_only").sum()),
        "intraday_only": int((daily_join["_merge"] == "right_only").sum()),
        "exact_ohlc_match": daily_checks,
        "all_ohlc_exact": bool(all(daily_checks.values())),
        "volume_comparison": "Not performed: Fugle documents index intraday volume as turnover amount and daily volume as shares.",
    },
    "volume_unit_note": "Index 1m/3m/5m/10m/15m/30m/60m volume is turnover amount; index D/W/M volume is shares, per Fugle documentation.",
}
(OUT / "IX0001_index_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=2))

if not all(hour_checks.values()):
    raise RuntimeError("加權指數 15m 彙整與原生 60m 不一致")
if not all(daily_checks.values()):
    raise RuntimeError("加權指數原生日線與 15m 彙整 OHLC 不一致")
