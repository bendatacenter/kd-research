
import os
import requests
import pandas as pd

API_KEY = os.environ.get("FUGLE_API_KEY")

if not API_KEY:
    raise RuntimeError("找不到 FUGLE_API_KEY，請檢查 GitHub Secrets")

url = (
    "https://api.fugle.tw/marketdata/v1.0/"
    "stock/historical/candles/2330"
)

params = {
    "timeframe": "15",
    "from": "2026-12-29",
    "to": "2026-12-29",
    "fields": "open,high,low,close,volume",
    "sort": "asc"
}

headers = {
    "X-API-KEY": API_KEY
}

response = requests.get(
    url,
    params=params,
    headers=headers,
    timeout=30
)

if response.status_code != 200:
    raise RuntimeError(
        f"Fugle API 錯誤：HTTP {response.status_code}；"
        f"{response.text[:500]}"
    )

result = response.json()
data = result.get("data", [])

if not data:
    raise RuntimeError("API 有回應，但沒有取得 K 線資料")

df = pd.DataFrame(data)

os.makedirs("data/test", exist_ok=True)
df.to_csv(
    "data/test/2330_15m_test.csv",
    index=False,
    encoding="utf-8-sig"
)

print("測試成功")
print("股票：2330 台積電")
print("週期：15 分鐘")
print("資料筆數：", len(df))
print("第一筆：", df.iloc[0]["date"])
print("最後一筆：", df.iloc[-1]["date"])
