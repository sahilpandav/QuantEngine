import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from quantengine import Candle, IntervalGap, find_interval_gaps, load_ohlcv_csv


class CsvDataTests(unittest.TestCase):
    def load_text(self, text: str):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "prices.csv"
            path.write_text(text, encoding="utf-8")
            return load_ohlcv_csv(path)

    def test_loads_and_normalizes_utc(self) -> None:
        candles = self.load_text(
            "timestamp,open,high,low,close,volume\n"
            "2025-01-01T09:30:00+05:30,100,110,95,105,1000\n"
            "2025-01-02T09:30:00+05:30,105,112,100,108,0\n"
        )
        self.assertEqual(len(candles), 2)
        self.assertEqual(candles[0].timestamp, datetime(2025, 1, 1, 4, 0, tzinfo=timezone.utc))
        self.assertEqual(candles[0].close, 105)

    def test_rejects_invalid_rows_with_line_number(self) -> None:
        rows = (
            "2025-01-01T00:00:00Z,100,102,95,105,100",
            "2025-01-01T00:00:00Z,100,110,95,105,-1",
            "2025-01-01T00:00:00,100,110,95,105,100",
            "2025-01-01T00:00:00Z,0,110,95,105,100",
        )
        for row in rows:
            with self.subTest(row=row), self.assertRaisesRegex(ValueError, "CSV line 2"):
                self.load_text("timestamp,open,high,low,close,volume\n" + row + "\n")

    def test_rejects_duplicates_and_out_of_order_rows(self) -> None:
        first = "2025-01-02T00:00:00Z,100,110,95,105,100\n"
        for second in (
            first,
            "2025-01-01T00:00:00Z,100,110,95,105,100\n",
        ):
            with self.subTest(second=second), self.assertRaisesRegex(ValueError, "CSV line 3"):
                self.load_text("timestamp,open,high,low,close,volume\n" + first + second)

    def test_rejects_missing_columns(self) -> None:
        with self.assertRaisesRegex(ValueError, "CSV must contain columns"):
            self.load_text("timestamp,close\n2025-01-01T00:00:00Z,100\n")


class IntervalGapTests(unittest.TestCase):
    @staticmethod
    def candle(timestamp: datetime) -> Candle:
        return Candle(timestamp, 100, 100, 100, 100, 0)

    def test_reports_expected_and_observed_times_without_filling(self) -> None:
        first = datetime(2025, 1, 1, tzinfo=timezone.utc)
        second = first + timedelta(days=1)
        fourth = first + timedelta(days=3)
        candles = [self.candle(time) for time in (first, second, fourth)]

        self.assertEqual(find_interval_gaps(candles, timedelta(days=1)), [
            IntervalGap(second, first + timedelta(days=2), fourth),
        ])
        self.assertEqual(len(candles), 3)

    def test_normalizes_timezones_before_checking_elapsed_time(self) -> None:
        first = datetime(2025, 1, 1, 4, tzinfo=timezone.utc)
        offset = timezone(timedelta(hours=5, minutes=30))
        second = datetime(2025, 1, 2, 9, 30, tzinfo=offset)
        self.assertEqual(find_interval_gaps(
            (self.candle(time) for time in (first, second)), timedelta(days=1),
        ), [])

    def test_rejects_invalid_interval_or_timestamps(self) -> None:
        for interval in (timedelta(0), timedelta(days=-1), "1d"):
            with self.subTest(interval=interval), self.assertRaises(ValueError):
                find_interval_gaps([], interval)

        first = datetime(2025, 1, 1, tzinfo=timezone.utc)
        for timestamps in (
            (first, first),
            (first, first - timedelta(days=1)),
            (first, first + timedelta(hours=12)),
            (first, datetime(2025, 1, 2)),
        ):
            with self.subTest(timestamps=timestamps), self.assertRaises(ValueError):
                find_interval_gaps([self.candle(time) for time in timestamps],
                                   timedelta(days=1))


if __name__ == "__main__":
    unittest.main()
