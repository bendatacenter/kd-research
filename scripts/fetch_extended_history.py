"""Fetch six months of Fugle 15m regular-session history for approved research symbols.
Only 15m is fetched and retained as the raw intraday source.
60m and daily bars, plus indicators, are derived locally from 15m.
"""
import json
import os
import sys
from datetime import date
from pathlib import Path

# Make the repository root importable when this file is executed as a script.
REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import pandas as pd
import requests

from scripts.calculate_indicators import calculate, derive_60m, build_bollinger_events

API_KEY = os.environ.get("FUGLE_API_KEY")
if not API_KEY:
    raise RuntimeError("找不到 FUGLE_API_KEY；請確認 GitHub Actions Secret 設定")

SYMBOLS = ("2330", "2049")
END_DATE = date.today()
START_DATE = (pd.Timestamp(END_DATE) - pd.DateOffset(months=6)).date()
OUT = Path("data/extended")
OUT.mkdir(parents=True, exist_ok=True)
HEADERS = {"X-API-KEY": API_KEY}


def fetch_15m(symbol: str) -> pd.DataFrame:
    url = f"https://api.fugle.tw/marketdata/v1.0/stock/historical/candles/{symbol}"
    params = {
        "timeframe": "15",
        "from": START_DATE.isoformat(),
        "to": END_DATE.isoformat(),
        "fields": "open,high,low,close,volume",
        "sort": "asc",
    }
    response = requests.get(url, params=params, headers=HEADERS, timeout=90)
    if response.status_code != 200:
        raise RuntimeError(
            f"Fugle {symbol} 15m HTTP {response.status_code}: {response.text[:500]}"
        )
    rows = response.json().get("data", [])
    if not rows:
        raise RuntimeError(f"Fugle {symbol} 15m 回傳空資料")
    frame = pd.DataFrame(rows)
    required = ["date", "open", "high", "low", "close", "volume"]
    missing = [column for column in required if column not in frame.columns]
    if missing:
        raise RuntimeError(f"{symbol} 缺少欄位：{missing}")
    frame["date"] = pd.to_datetime(frame["date"], utc=True).dt.tz_convert("Asia/Taipei")
    frame = frame[required].sort_values("date").reset_index(drop=True)
    if frame["date"].duplicated().any():
        raise RuntimeError(f"{symbol} 15m 有重複時間戳")
    if frame["date"].min().date() < START_DATE or frame["date"].max().date() > END_DATE:
        raise RuntimeError(f"{symbol} 15m 回傳日期超出指定六個月區間")
    return frame


def save_frame(frame: pd.DataFrame, stem: str) -> dict:
    csv_path = OUT / f"{stem}.csv"
    parquet_path = OUT / f"{stem}.parquet"
    frame.to_csv(csv_path, index=False, encoding="utf-8-sig")
    frame.to_parquet(parquet_path, index=False, compression="zstd")
    return {
        "rows": int(len(frame)),
        "first_timestamp": str(frame["date"].iloc[0]),
        "last_timestamp": str(frame["date"].iloc[-1]),
        "csv_bytes": int(csv_path.stat().st_size),
        "parquet_zstd_bytes": int(parquet_path.stat().st_size),
    }


reports = {}
for symbol in SYMBOLS:
    m15 = fetch_15m(symbol)
    m60 = derive_60m(m15)
    daily = (
        m15.assign(trade_date=m15["date"].dt.date)
        .groupby("trade_date", as_index=False)
        .agg(open=("open", "first"), high=("high", "max"),
             low=("low", "min"), close=("close", "last"),
             volume=("volume", "sum"), bars_15m=("date", "count"))
        .rename(columns={"trade_date": "date"})
    )
    frames = {
        "15m": m15,
        "60m_derived": m60,
        "daily_derived": daily,
    }
    sizes = {}
    indicator_counts = {}
    for timeframe, frame in frames.items():
        sizes[timeframe] = save_frame(frame, f"{symbol}_{timeframe}")
        result = calculate(frame, timeframe)
        save_frame(result, f"{symbol}_{timeframe}_indicators")
        events = build_bollinger_events(result)
        events.to_csv(
            OUT / f"{symbol}_{timeframe}_bollinger_events.csv",
            index=False, encoding="utf-8-sig"
        )
        indicator_counts[timeframe] = {
            "valid_kd_rows": int(result["K"].notna().sum()),
            "valid_macd_rows": int(result["DIF"].notna().sum()),
            "valid_bb_rows": int(result["BB_UPPER"].notna().sum()),
            "bollinger_event_rows": int(len(events)),
        }
    daily_counts = m15.groupby(m15["date"].dt.date).size()
    reports[symbol] = {
        "bars": sizes,
        "indicator_valid_rows": indicator_counts,
        "trading_sessions": int(daily_counts.size),
        "15m_bars_per_session_min": int(daily_counts.min()),
        "15m_bars_per_session_max": int(daily_counts.max()),
        "duplicate_15m_timestamps": int(m15["date"].duplicated().sum()),
        "raw_intraday_source": "Fugle historical 15m; regular-session whole-share candles",
        "derived_timeframes": ["60m", "daily"],
    }

report = {
    "start_date": START_DATE.isoformat(),
    "end_date": END_DATE.isoformat(),
    "requested_calendar_months": 6,
    "symbols": reports,
    "method": "Fetch 15m only; derive 60m and daily locally; no native 60m fetch.",
    "volume_note": "Volume retained as returned by Fugle; no unit conversion applied.",
    "indicator_parameters": {
        "KD": "RSV 9, recursive K 3, D 3, initial K/D 50",
        "MACD": "TA-Lib 12,26,9; histogram 2*(DIF-DEA)",
        "Bollinger": "TA-Lib 20-period SMA +/-2 standard deviations",
        "moving_averages": "SMA 5,10,20,60",
    },
}
(OUT / "extended_history_report.json").write_text(
    json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(json.dumps(report, ensure_ascii=False, indent=2))
