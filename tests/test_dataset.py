import csv
import math
import tempfile
import unittest
from dataclasses import replace
from datetime import datetime, timedelta, timezone
from pathlib import Path

from quantengine import load_ohlcv_csv, summarize_candles


class DatasetSummaryTests(unittest.TestCase):
    def setUp(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples/sample_prices.csv"
        self.candles = load_ohlcv_csv(sample)

    def test_fingerprint_is_stable_across_timezones_and_csv_roundtrip(self) -> None:
        original = summarize_candles(self.candles)
        offset = timezone(timedelta(hours=5, minutes=30))
        shifted = [replace(candle, timestamp=candle.timestamp.astimezone(offset))
                   for candle in self.candles]
        self.assertEqual(summarize_candles(iter(shifted)), original)

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "snapshot.csv"
            with path.open("w", encoding="utf-8", newline="") as target:
                writer = csv.writer(target)
                writer.writerow(("timestamp", "open", "high", "low", "close", "volume"))
                for candle in self.candles:
                    writer.writerow((candle.timestamp.isoformat(), candle.open,
                                     candle.high, candle.low, candle.close, candle.volume))
            reloaded = load_ohlcv_csv(path)

        self.assertEqual(summarize_candles(reloaded), original)
        self.assertEqual(original.candle_count, 8)
        self.assertEqual(original.first_timestamp, self.candles[0].timestamp)
        self.assertEqual(original.last_timestamp, self.candles[-1].timestamp)
        self.assertEqual(original.content_sha256,
                         "4df2209d4b4f4195f4f3464fb47764b38fa0f9e0db9bdc81c6e64da28b920cac")

    def test_changed_valid_candle_changes_fingerprint(self) -> None:
        changed = self.candles.copy()
        changed[-1] = replace(changed[-1], high=11, close=11)
        original_hash = summarize_candles(self.candles).content_sha256
        self.assertNotEqual(summarize_candles(changed).content_sha256, original_hash)

        changed[-1] = replace(self.candles[-1], volume=self.candles[-1].volume + 1)
        self.assertNotEqual(summarize_candles(changed).content_sha256, original_hash)

    def test_empty_and_invalid_datasets(self) -> None:
        empty = summarize_candles([])
        self.assertEqual(empty.candle_count, 0)
        self.assertIsNone(empty.first_timestamp)
        self.assertIsNone(empty.last_timestamp)
        self.assertEqual(len(empty.content_sha256), 64)

        first = self.candles[0]
        invalid_sets = (
            [replace(first, timestamp=datetime(2025, 1, 1))],
            [first, first],
            [replace(first, close=math.nan)],
            [replace(first, high=first.low - 1)],
        )
        for candles in invalid_sets:
            with self.subTest(candles=candles), self.assertRaises(ValueError):
                summarize_candles(candles)


if __name__ == "__main__":
    unittest.main()
