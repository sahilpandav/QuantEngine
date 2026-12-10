import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from quantengine import load_ohlcv_csv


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


if __name__ == "__main__":
    unittest.main()
