"""Calculate Taiwan-style KD and MACD for the authorized 2330 benchmark only.

KD: RSV(n) from rolling high/low; K and D use recursive smoothing
K_t = (2/3) K_(t-1) + (1/3) RSV_t; D_t = (2/3) D_(t-1) + (1/3) K_t.
Initial K and D are 50. Default periods: RSV=9, K smoothing=3, D smoothing=3.

MACD: TA-Lib MACD, defaults fast=12, slow=26, signal=9.
Histogram is (DIF - DEA) * 2, matching the common Taiwan chart convention.
All parameters and source lineage are recorded in JSON.
"""
import json
from pathlib import Path

import numpy as np
import pandas as pd
import talib

ROOT = Path("data/benchmark")
SYMBOL = "2330"  # Do not add symbols without user authorization.
KD_RSV = 9
KD_K = 3
KD_D = 3
MACD_FAST = 12
MACD_SLOW = 26
MACD_SIGNAL = 9
BB_PERIOD = 20
BB_STD_UP = 2.0
BB_STD_DOWN = 2.0
MA_PERIODS = (5, 10, 20, 60)


def calculate_kd(frame: pd.DataFrame) -> pd.DataFrame:
    high = pd.to_numeric(frame["high"], errors="raise")
    low = pd.to_numeric(frame["low"], errors="raise")
    close = pd.to_numeric(frame["close"], errors="raise")
    lowest = low.rolling(KD_RSV, min_periods=KD_RSV).min()
    highest = high.rolling(KD_RSV, min_periods=KD_RSV).max()
    span = highest - lowest
    rsv = ((close - lowest) / span * 100.0).where(span != 0)
    # Keep the first KD_RSV-1 bars missing; initialize recursion at first valid RSV.
    # A zero range after warm-up uses RSV=50.
    rsv = rsv.mask(span.eq(0), 50.0)
    k_values, d_values = [], []
    k_prev = d_prev = 50.0
    for value in rsv.to_numpy(dtype=float):
        if np.isnan(value):
            k_values.append(np.nan)
            d_values.append(np.nan)
            continue
        k_prev = ((KD_K - 1) * k_prev + value) / KD_K
        d_prev = ((KD_D - 1) * d_prev + k_prev) / KD_D
        k_values.append(k_prev)
        d_values.append(d_prev)
    return pd.DataFrame({"RSV": rsv, "K": k_values, "D": d_values, "J": 3*np.array(k_values)-2*np.array(d_values)})


def calculate(frame: pd.DataFrame, timeframe: str) -> pd.DataFrame:
    out = frame.copy()
    close = pd.to_numeric(out["close"], errors="raise").to_numpy(dtype=float)
    dif, dea, hist = talib.MACD(close, fastperiod=MACD_FAST, slowperiod=MACD_SLOW, signalperiod=MACD_SIGNAL)
    kd = calculate_kd(out)
    out = pd.concat([out.reset_index(drop=True), kd], axis=1)
    out["DIF"] = dif
    out["DEA"] = dea
    out["MACD_HIST_2X"] = (dif - dea) * 2.0

    # Simple moving averages of closing price.
    for period in MA_PERIODS:
        out[f"MA{period}"] = talib.SMA(close, timeperiod=period)

    # Bollinger Bands: 20-period SMA with +/-2 standard deviations.
    upper, middle, lower = talib.BBANDS(
        close, timeperiod=BB_PERIOD, nbdevup=BB_STD_UP,
        nbdevdn=BB_STD_DOWN, matype=0
    )
    out["BB_UPPER"] = upper
    out["BB_MIDDLE"] = middle
    out["BB_LOWER"] = lower

    # Record both intrabar penetration and closing-price confirmation.
    high = pd.to_numeric(out["high"], errors="raise").to_numpy(dtype=float)
    low = pd.to_numeric(out["low"], errors="raise").to_numpy(dtype=float)
    out["BB_UPPER_TOUCH"] = high > upper
    out["BB_LOWER_TOUCH"] = low < lower
    out["BB_UPPER_CLOSE_BREAK"] = close > upper
    out["BB_LOWER_CLOSE_BREAK"] = close < lower
    out["BB_BREAK_EVENT"] = np.select(
        [out["BB_UPPER_CLOSE_BREAK"], out["BB_LOWER_CLOSE_BREAK"],
         out["BB_UPPER_TOUCH"], out["BB_LOWER_TOUCH"]],
        ["upper_close_break", "lower_close_break", "upper_intrabar_touch", "lower_intrabar_touch"],
        default=""
    )
    out["timeframe"] = timeframe
    return out


def build_bollinger_events(result: pd.DataFrame) -> pd.DataFrame:
    """Return one row per Bollinger event; multiple event types may share a candle."""
    event_columns = {
        "BB_UPPER_TOUCH": "upper_intrabar_penetration",
        "BB_LOWER_TOUCH": "lower_intrabar_penetration",
        "BB_UPPER_CLOSE_BREAK": "upper_close_breakout",
        "BB_LOWER_CLOSE_BREAK": "lower_close_breakout",
    }
    event_frames = []
    columns = ["date", "open", "high", "low", "close", "BB_UPPER", "BB_LOWER"]
    for flag, event_name in event_columns.items():
        selected = result.loc[result[flag].fillna(False), columns].copy()
        selected["event_type"] = event_name
        event_frames.append(selected)
    if not event_frames:
        return pd.DataFrame(columns=columns + ["event_type"])
    return pd.concat(event_frames, ignore_index=True).sort_values(
        ["date", "event_type"]
    ).reset_index(drop=True)


def derive_60m(m15: pd.DataFrame) -> pd.DataFrame:
    x = m15.copy()
    x["date"] = pd.to_datetime(x["date"])
    x["hour_start"] = x["date"].dt.floor("60min")
    return (x.groupby("hour_start", as_index=False)
            .agg(open=("open", "first"), high=("high", "max"),
                 low=("low", "min"), close=("close", "last"),
                 volume=("volume", "sum"))
            .rename(columns={"hour_start": "date"}))


def main():
    source = ROOT / f"{SYMBOL}_15m.csv"
    if not source.exists():
        raise FileNotFoundError(f"Missing {source}; run the Fugle data benchmark first.")
    m15 = pd.read_csv(source, parse_dates=["date"])
    if m15["date"].duplicated().any():
        raise RuntimeError("2330 15m input contains duplicate timestamps")
    m60 = derive_60m(m15)
    daily = (m15.assign(trade_date=m15["date"].dt.date)
             .groupby("trade_date", as_index=False)
             .agg(open=("open", "first"), high=("high", "max"),
                  low=("low", "min"), close=("close", "last"),
                  volume=("volume", "sum"))
             .rename(columns={"trade_date": "date"}))
    results = {}
    for timeframe, frame in [("15m", m15), ("60m_derived", m60), ("daily_derived", daily)]:
        result = calculate(frame, timeframe)
        path = ROOT / f"{SYMBOL}_{timeframe}_indicators.csv"
        result.to_csv(path, index=False, encoding="utf-8-sig")
        results[timeframe] = {
            "rows": int(len(result)),
            "output": str(path),
            "first_timestamp": str(result["date"].iloc[0]),
            "last_timestamp": str(result["date"].iloc[-1]),
            "valid_kd_rows": int(result["K"].notna().sum()),
            "valid_macd_rows": int(result["DIF"].notna().sum()),
            "valid_bb_rows": int(result["BB_UPPER"].notna().sum()),
            "bb_upper_intrabar_events": int(result["BB_UPPER_TOUCH"].fillna(False).sum()),
            "bb_lower_intrabar_events": int(result["BB_LOWER_TOUCH"].fillna(False).sum()),
            "bb_upper_close_breaks": int(result["BB_UPPER_CLOSE_BREAK"].fillna(False).sum()),
            "bb_lower_close_breaks": int(result["BB_LOWER_CLOSE_BREAK"].fillna(False).sum()),
        }
        events = build_bollinger_events(result)
        events.to_csv(ROOT / f"{SYMBOL}_{timeframe}_bollinger_events.csv", index=False, encoding="utf-8-sig")
    metadata = {
        "symbol": SYMBOL,
        "source": "Fugle native 15m CSV",
        "derived_timeframes": "60m and daily derived from 15m; no native 60m used for production indicators",
        "kd": {"method": "RSV rolling high/low then recursive K/D smoothing", "rsv_period": KD_RSV,
               "k_smoothing": KD_K, "d_smoothing": KD_D, "initial_k": 50, "initial_d": 50,
               "j_formula": "3*K - 2*D", "flat_range_policy": "RSV=50"},
        "macd": {"library": "TA-Lib", "fast": MACD_FAST, "slow": MACD_SLOW, "signal": MACD_SIGNAL,
                 "dif": "EMA(close, fast) - EMA(close, slow)", "dea": "EMA(DIF, signal)",
                 "histogram": "2*(DIF-DEA)"},
        "moving_averages": {"method": "SMA of close", "periods": list(MA_PERIODS)},
        "bollinger_bands": {"library": "TA-Lib", "period": BB_PERIOD,
                            "upper_stddev": BB_STD_UP, "lower_stddev": BB_STD_DOWN,
                            "middle": "20-period SMA",
                            "event_recording": ["intrabar high > upper", "intrabar low < lower",
                                                "close > upper", "close < lower"],
                            "event_outputs": "one CSV per timeframe; all four event flags also stored in indicator CSV"},
        "rounding": "No rounding in stored numeric columns",
        "outputs": results,
    }
    (ROOT / f"{SYMBOL}_indicator_parameters.json").write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(metadata, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
