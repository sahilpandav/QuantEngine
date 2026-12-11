import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from quantengine import Candle, cached_binance_history, load_ohlcv_csv


class CacheTests(unittest.TestCase):
    def setUp(self) -> None:
        self.start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        self.end = self.start + timedelta(days=2)
        self.candle = Candle(self.start, 100, 110, 95, 105, 10)

    @patch("quantengine.cache.fetch_binance_history")
    def test_cache_hit_avoids_a_second_download(self, fetch) -> None:
        fetch.return_value = [self.candle]
        with tempfile.TemporaryDirectory() as directory:
            first = cached_binance_history("BTCUSDT", "1d", self.start, self.end, directory)
            second = cached_binance_history("BTCUSDT", "1d", self.start, self.end, directory)
            files = list(Path(directory).glob("*.csv"))

            self.assertEqual(first, [self.candle])
            self.assertEqual(second, first)
            self.assertEqual(len(files), 1)
            self.assertEqual(load_ohlcv_csv(files[0]), first)
            fetch.assert_called_once()

    @patch("quantengine.cache.fetch_binance_history")
    def test_refresh_replaces_the_snapshot(self, fetch) -> None:
        newer = Candle(self.start, 100, 120, 95, 115, 12)
        fetch.side_effect = [[self.candle], [newer]]
        with tempfile.TemporaryDirectory() as directory:
            cached_binance_history("BTCUSDT", "1d", self.start, self.end, directory)
            result = cached_binance_history(
                "BTCUSDT", "1d", self.start, self.end, directory, refresh=True,
            )
            self.assertEqual(result, [newer])
            self.assertEqual(cached_binance_history(
                "BTCUSDT", "1d", self.start, self.end, directory,
            ), [newer])
            self.assertEqual(fetch.call_count, 2)

    @patch("quantengine.cache.fetch_binance_history")
    def test_different_ranges_have_different_snapshots(self, fetch) -> None:
        fetch.return_value = [self.candle]
        with tempfile.TemporaryDirectory() as directory:
            cached_binance_history("BTCUSDT", "1d", self.start, self.end, directory)
            cached_binance_history(
                "BTCUSDT", "1d", self.start, self.end + timedelta(days=1), directory,
            )
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(len(list(Path(directory).glob("*.csv"))), 2)

    @patch("quantengine.cache.fetch_binance_history")
    def test_empty_result_is_cached(self, fetch) -> None:
        fetch.return_value = []
        with tempfile.TemporaryDirectory() as directory:
            self.assertEqual(cached_binance_history(
                "BTCUSDT", "1d", self.start, self.end, directory,
            ), [])
            self.assertEqual(cached_binance_history(
                "BTCUSDT", "1d", self.start, self.end, directory,
            ), [])
            fetch.assert_called_once()

    @patch("quantengine.cache.fetch_binance_history")
    def test_invalid_dates_do_not_create_a_cache_file(self, fetch) -> None:
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaisesRegex(ValueError, "timezone"):
                cached_binance_history(
                    "BTCUSDT", "1d", self.start.replace(tzinfo=None), self.end, directory,
                )
            self.assertEqual(list(Path(directory).iterdir()), [])
            fetch.assert_not_called()
