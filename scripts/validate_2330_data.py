from pathlib import Path
import json
import pandas as pd

ROOT = Path(".")
DATA = ROOT / "data" / "test"
OUT = ROOT / "reports" / "benchmark_2330_2026-12-29"
OUT.mkdir(parents=True, exist_ok=True)

p15 = DATA / "2330_15m_test.csv"
p60 = DATA / "2330_60m_test.csv"
if not p15.exists() or not p60.exists():
    raise FileNotFoundError("缺少 2330 15m/60m CSV；請先執行 Fugle 擷取步驟")

def load(path):
    df = pd.read_csv(path)
    required = ["date", "open", "high", "low", "close", "volume"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"{path} 欄位缺少：{missing}")
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").reset_index(drop=True)
    return df

m15, m60 = load(p15), load(p60)
for name, df in [("15m", m15), ("60m", m60)]:
    if df["date"].duplicated().any():
        raise ValueError(f"{name} 有重複時間戳")
    if df[["open","high","low","close","volume"]].isna().any().any():
        raise ValueError(f"{name} 有空值")

# Build 60m buckets from 15m bars, anchored at 09:00 Taipei market time.
m15["bucket"] = (m15["date"] - pd.Timedelta(hours=9)).dt.floor("60min") + pd.Timedelta(hours=9)
agg = m15.groupby("bucket", sort=True).agg(
    open=("open", "first"),
    high=("high", "max"),
    low=("low", "min"),
    close=("close", "last"),
    volume=("volume", "sum"),
).reset_index().rename(columns={"bucket":"date"})

compare = m60.merge(agg, on="date", how="outer", suffixes=("_native","_from15"), indicator=True)
fields = ["open","high","low","close","volume"]
compare["all_fields_match"] = compare["_merge"].eq("both")
for f in fields:
    compare[f + "_match"] = compare[f + "_native"].eq(compare[f + "_from15"])
    compare["all_fields_match"] &= compare[f + "_match"]
compare.to_csv(OUT / "native60m_vs_aggregated15m.csv", index=False, encoding="utf-8-sig")

# Measure real CSV and Parquet sizes using the same data and compression.
parquet15, parquet60 = OUT / "2330_15m.parquet", OUT / "2330_60m.parquet"
m15.drop(columns=["bucket"], errors="ignore").to_parquet(parquet15, index=False, compression="snappy")
m60.to_parquet(parquet60, index=False, compression="snappy")

daily = m15.agg(
    open=("open","first"), high=("high","max"), low=("low","min"),
    close=("close","last"), volume=("volume","sum")
).to_dict()

result = {
    "symbol":"2330",
    "date":str(m15["date"].dt.date.iloc[0]),
    "rows_15m":int(len(m15)),
    "rows_60m_native":int(len(m60)),
    "rows_60m_aggregated":int(len(agg)),
    "native60m_vs_15m_all_match":bool(compare["all_fields_match"].all()),
    "hourly_match_rows":int(compare["all_fields_match"].sum()),
    "hourly_compared_rows":int(len(compare)),
    "csv_bytes":{"15m":p15.stat().st_size,"60m":p60.stat().st_size},
    "parquet_snappy_bytes":{"15m":parquet15.stat().st_size,"60m":parquet60.stat().st_size},
    "daily_ohlcv_from_15m":{k:(float(v) if k!="volume" else int(v)) for k,v in daily.items()},
    "timestamp_15m":{"first":str(m15.date.iloc[0]),"last":str(m15.date.iloc[-1])},
    "timestamp_60m":{"first":str(m60.date.iloc[0]),"last":str(m60.date.iloc[-1])},
    "volume_unit":"沿用 Fugle 回傳單位；本報告不自行換算成張或股",
}
(OUT / "benchmark_summary.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding="utf-8")
print(json.dumps(result,ensure_ascii=False,indent=2))
if not result["native60m_vs_15m_all_match"]:
    raise AssertionError("原生60m與15m彙整結果不完全一致，請檢查比較CSV")
