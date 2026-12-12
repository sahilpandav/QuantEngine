import tempfile
import unittest
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from quantengine import (Candle, CorporateAction, ParquetProvider,
                         YahooDailyData, YahooDailyProvider, cached_yahoo_daily,
                         fetch_yahoo_daily, inspect_daily_sessions, load_parquet,
                         resample_fixed, save_parquet, summarize_candles)


class YahooDailyTests(unittest.TestCase):
    @patch("quantengine.yahoo.yf.Ticker")
    def test_normalizes_exchange_times_and_preserves_actions(self, ticker) -> None:
        frame = pd.DataFrame({
            "Open": [100, 50], "High": [110, 55], "Low": [90, 45],
            "Close": [105, 52], "Volume": [1000, 1200],
            "Dividends": [0, 1.25], "Stock Splits": [0, 2],
        }, index=pd.DatetimeIndex(["2025-01-02", "2025-01-03"],
                                  tz="America/New_York"))
        ticker.return_value.history.return_value = frame
        data = fetch_yahoo_daily("SPY", date(2025, 1, 2), date(2025, 1, 4))
        self.assertEqual(data.candles[0].timestamp,
                         datetime(2025, 1, 2, 5, tzinfo=timezone.utc))
        self.assertEqual(data.candles[1].close, 52)
        self.assertEqual(data.actions, [CorporateAction(date(2025, 1, 3), 1.25, 2)])
        self.assertEqual(ticker.return_value.history.call_args.kwargs["auto_adjust"], True)
        self.assertEqual(YahooDailyProvider("SPY", date(2025, 1, 2),
                                           date(2025, 1, 4)).describe_request().price_adjustment,
                         "yahoo_split_dividend_adjusted_ohlc")

    @patch("quantengine.yahoo.yf.Ticker")
    def test_rejects_invalid_vendor_rows_and_dates(self, ticker) -> None:
        frame = pd.DataFrame({
            "Open": [100], "High": [101], "Low": [99],
            "Close": [float("nan")], "Volume": [10],
        }, index=pd.DatetimeIndex(["2025-01-02"], tz="America/New_York"))
        ticker.return_value.history.return_value = frame
        with self.assertRaisesRegex(ValueError, "invalid OHLCV"):
            fetch_yahoo_daily("SPY", date(2025, 1, 2), date(2025, 1, 4))
        with self.assertRaisesRegex(ValueError, "ordered dates"):
            fetch_yahoo_daily("SPY", date(2025, 1, 4), date(2025, 1, 2))

    @patch("quantengine.yahoo.yf.Ticker")
    def test_empty_range_and_split_adjusted_policy(self, ticker) -> None:
        ticker.return_value.history.return_value = pd.DataFrame()
        self.assertEqual(fetch_yahoo_daily("SPY", date(2025, 1, 2),
                                           date(2025, 1, 4), auto_adjust=False),
                         YahooDailyData([], []))
        self.assertFalse(ticker.return_value.history.call_args.kwargs["auto_adjust"])
        self.assertEqual(YahooDailyProvider("SPY", date(2025, 1, 2),
                                           date(2025, 1, 4),
                                           auto_adjust=False).describe_request().price_adjustment,
                         "yahoo_split_adjusted_ohlc")


class ParquetAndCacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.candles = [Candle(datetime(2025, 1, 2, 5, tzinfo=timezone.utc),
                               100, 110, 90, 105, 1000)]

    def test_parquet_roundtrip_preserves_content_hash(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bars.parquet"
            save_parquet(path, self.candles)
            loaded = load_parquet(path)
            self.assertEqual(loaded, self.candles)
            self.assertEqual(ParquetProvider(path).load(), loaded)
            self.assertEqual(summarize_candles(loaded).content_sha256,
                             summarize_candles(self.candles).content_sha256)

    @patch("quantengine.yahoo_cache.fetch_yahoo_daily")
    def test_yahoo_cache_hit_and_refresh_preserve_actions(self, fetch) -> None:
        start, end = date(2025, 1, 2), date(2025, 1, 4)
        first = YahooDailyData(self.candles, [CorporateAction(start, 0.25, 0)])
        later = YahooDailyData(self.candles, [CorporateAction(start, 0.5, 0)])
        fetch.side_effect = [first, later]
        with tempfile.TemporaryDirectory() as directory:
            provider = YahooDailyProvider("SPY", start, end, cache_dir=directory)
            self.assertEqual(provider.load_dataset(), first)
            self.assertEqual(provider.load_dataset(), first)
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(cached_yahoo_daily("SPY", start, end, directory,
                                               refresh=True), later)
            self.assertEqual(provider.load_dataset(), later)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(len(list(Path(directory).glob("*.parquet"))), 1)

    @patch("quantengine.yahoo_cache.fetch_yahoo_daily")
    def test_yahoo_cache_rejects_changed_candles_without_manifest_update(self, fetch) -> None:
        start, end = date(2025, 1, 2), date(2025, 1, 4)
        fetch.return_value = YahooDailyData(self.candles, [])
        with tempfile.TemporaryDirectory() as directory:
            cached_yahoo_daily("SPY", start, end, directory)
            path = next(Path(directory).glob("*.parquet"))
            save_parquet(path, [Candle(self.candles[0].timestamp,
                                       100, 110, 90, 106, 1000)])
            with self.assertRaisesRegex(ValueError, "manifest does not match"):
                cached_yahoo_daily("SPY", start, end, directory)
            fetch.assert_called_once()


class DataQualityTests(unittest.TestCase):
    def test_fixed_resampling_uses_open_high_low_close_and_sum_volume(self) -> None:
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        candles = [
            Candle(start, 100, 105, 99, 103, 10),
            Candle(start + timedelta(hours=1), 103, 107, 101, 106, 12),
        ]
        self.assertEqual(resample_fixed(candles, timedelta(hours=1),
                                        timedelta(hours=2)),
                         [Candle(start, 100, 107, 99, 106, 22)])
        with self.assertRaisesRegex(ValueError, "missing"):
            resample_fixed([candles[0], Candle(start + timedelta(hours=2),
                                             103, 107, 101, 106, 12)],
                           timedelta(hours=1), timedelta(hours=2))
        with self.assertRaisesRegex(ValueError, "complete"):
            resample_fixed(candles[:1], timedelta(hours=1), timedelta(hours=2))

    def test_exchange_holiday_is_not_called_missing_data(self) -> None:
        rows = [Candle(datetime(2025, 1, day, 5, tzinfo=timezone.utc),
                       100, 100, 100, 100, 1) for day in (17, 21)]
        coverage = inspect_daily_sessions(rows, "XNYS", date(2025, 1, 17),
                                          date(2025, 1, 22))
        self.assertEqual(coverage.missing_sessions, ())
        self.assertNotIn(date(2025, 1, 20), coverage.expected_sessions)
        self.assertEqual(inspect_daily_sessions(rows[:1], "XNYS",
                                                date(2025, 1, 17),
                                                date(2025, 1, 22)).missing_sessions,
                         (date(2025, 1, 21),))


if __name__ == "__main__":
    unittest.main()
