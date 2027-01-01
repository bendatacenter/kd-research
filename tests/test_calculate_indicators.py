import unittest

import numpy as np
import pandas as pd

from scripts.calculate_indicators import calculate, calculate_kd, derive_60m


class IndicatorTests(unittest.TestCase):
    def test_kd_warmup_and_recursive_initialization(self):
        frame = pd.DataFrame({
            "high": np.arange(10, 22, dtype=float),
            "low": np.arange(8, 20, dtype=float),
            "close": np.arange(9, 21, dtype=float),
        })
        kd = calculate_kd(frame)
        self.assertTrue(kd.loc[:7, ["RSV", "K", "D"]].isna().all().all())
        self.assertTrue(np.isfinite(kd.loc[8, "K"]))
        rsv = kd.loc[8, "RSV"]
        expected_k = (2 * 50.0 + rsv) / 3
        expected_d = (2 * 50.0 + expected_k) / 3
        self.assertAlmostEqual(kd.loc[8, "K"], expected_k)
        self.assertAlmostEqual(kd.loc[8, "D"], expected_d)

    def test_flat_nine_bar_range_uses_rsv_50(self):
        frame = pd.DataFrame({
            "high": [10.0] * 12,
            "low": [10.0] * 12,
            "close": [10.0] * 12,
        })
        kd = calculate_kd(frame)
        self.assertTrue((kd.loc[8:, "RSV"] == 50.0).all())
        self.assertTrue(np.allclose(kd.loc[8:, "K"], 50.0))
        self.assertTrue(np.allclose(kd.loc[8:, "D"], 50.0))

    def test_indicator_columns_and_simultaneous_band_touches(self):
        n = 80
        frame = pd.DataFrame({
            "date": pd.date_range("2026-01-01", periods=n, freq="15min", tz="Asia/Taipei"),
            "open": [100.0] * n,
            "high": [101.0] * (n - 1) + [200.0],
            "low": [99.0] * (n - 1) + [0.0],
            "close": [100.0] * n,
            "volume": [1000] * n,
        })
        out = calculate(frame, "15m")
        for col in ["K", "D", "J", "DIF", "DEA", "MACD_HIST_2X",
                    "MA5", "MA10", "MA20", "MA60",
                    "BB_UPPER", "BB_MIDDLE", "BB_LOWER",
                    "BB_UPPER_TOUCH", "BB_LOWER_TOUCH",
                    "BB_UPPER_CLOSE_BREAK", "BB_LOWER_CLOSE_BREAK"]:
            self.assertIn(col, out.columns)
        self.assertTrue(bool(out.loc[n - 1, "BB_UPPER_TOUCH"]))
        self.assertTrue(bool(out.loc[n - 1, "BB_LOWER_TOUCH"]))
        self.assertGreater(out["DIF"].notna().sum(), 0)
        self.assertGreater(out["MA60"].notna().sum(), 0)

    def test_derived_60m_includes_1330_closing_auction_bar(self):
        frame = pd.DataFrame({
            "date": pd.to_datetime([
                "2026-01-05 13:00:00+08:00",
                "2026-01-05 13:30:00+08:00",
            ]),
            "open": [100.0, 105.0],
            "high": [103.0, 110.0],
            "low": [99.0, 104.0],
            "close": [102.0, 109.0],
            "volume": [100, 50],
        })
        out = derive_60m(frame)
        self.assertEqual(len(out), 1)
        self.assertEqual(out.loc[0, "open"], 100.0)
        self.assertEqual(out.loc[0, "high"], 110.0)
        self.assertEqual(out.loc[0, "low"], 99.0)
        self.assertEqual(out.loc[0, "close"], 109.0)
        self.assertEqual(out.loc[0, "volume"], 150)


if __name__ == "__main__":
    unittest.main()
