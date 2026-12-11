import json
import unittest
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from unittest.mock import patch

from quantengine import fetch_binance_history, fetch_binance_klines


class FakeResponse:
    def __init__(self, rows):
        self.rows = rows

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self):
        return json.dumps(self.rows).encode("utf-8")


class BinanceTests(unittest.TestCase):
    @patch("quantengine.binance.urlopen")
    def test_history_pages_through_a_bounded_range(self, open_url) -> None:
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        end = start + timedelta(minutes=1001)
        start_ms = int(start.timestamp() * 1000)
        rows = [
            [start_ms + minute * 60_000, "100", "110", "95", "105", "10",
             start_ms + (minute + 1) * 60_000 - 1]
            for minute in range(1001)
        ]
        open_url.side_effect = [FakeResponse(rows[:1000]), FakeResponse(rows[1000:])]

        candles = fetch_binance_history("BTCUSDT", "1m", start, end)

        self.assertEqual(len(candles), 1001)
        self.assertEqual(candles[0].timestamp, start)
        self.assertEqual(candles[-1].timestamp, start + timedelta(minutes=1000))
        queries = [parse_qs(urlparse(call.args[0]).query) for call in open_url.call_args_list]
        self.assertEqual(len(queries), 2)
        self.assertEqual(queries[0]["startTime"], [str(start_ms)])
        self.assertEqual(queries[1]["startTime"], [str(rows[999][0] + 1)])
        self.assertEqual(queries[0]["endTime"], [str(int(end.timestamp() * 1000) - 1)])
        self.assertEqual(queries[1]["endTime"], queries[0]["endTime"])
        self.assertTrue(all(query["limit"] == ["1000"] for query in queries))

    @patch("quantengine.binance.urlopen")
    def test_history_rejects_invalid_dates_before_request(self, open_url) -> None:
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        for first, last in (
            (start.replace(tzinfo=None), start + timedelta(days=1)),
            (start, (start + timedelta(days=1)).replace(tzinfo=None)),
            (start, start),
            (start + timedelta(days=1), start),
        ):
            with self.subTest(first=first, last=last), self.assertRaises(ValueError):
                fetch_binance_history("BTCUSDT", "1d", first, last)
        open_url.assert_not_called()

    @patch("quantengine.binance.urlopen")
    def test_history_rejects_an_overlapping_second_page(self, open_url) -> None:
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        start_ms = int(start.timestamp() * 1000)
        rows = [
            [start_ms + minute * 60_000, "100", "110", "95", "105", "10",
             start_ms + (minute + 1) * 60_000 - 1]
            for minute in range(1000)
        ]
        open_url.side_effect = [FakeResponse(rows), FakeResponse([rows[-1]])]

        with self.assertRaisesRegex(ValueError, "duplicate or out-of-order pages"):
            fetch_binance_history("BTCUSDT", "1m", start, start + timedelta(minutes=1001))

    @patch("quantengine.binance.urlopen")
    def test_fetches_public_klines_and_excludes_open_candle(self, open_url) -> None:
        open_url.return_value = FakeResponse([
            [1735689600000, "100", "110", "95", "105", "10", 1735775999999],
            [9999999999999, "105", "110", "100", "108", "12", 10000000000000],
        ])
        candles = fetch_binance_klines("BTCUSDT", "1d", 2)
        self.assertEqual(len(candles), 1)
        self.assertEqual(candles[0].close, 105)
        self.assertEqual(candles[0].volume, 10)
        url = open_url.call_args.args[0]
        self.assertIn("data-api.binance.vision/api/v3/klines", url)
        self.assertIn("symbol=BTCUSDT", url)
        self.assertIn("interval=1d", url)
        self.assertIn("limit=2", url)

    def test_rejects_invalid_parameters_before_request(self) -> None:
        for arguments in (("btcUSDT", "1d", 10), ("BTCUSDT", "bad", 10), ("BTCUSDT", "1d", 1001)):
            with self.subTest(arguments=arguments), self.assertRaises(ValueError):
                fetch_binance_klines(*arguments)

    @patch("quantengine.binance.urlopen")
    def test_rejects_invalid_ohlc(self, open_url) -> None:
        open_url.return_value = FakeResponse([
            [1735689600000, "100", "102", "95", "105", "10", 1735775999999],
        ])
        with self.assertRaisesRegex(ValueError, "Invalid Binance kline"):
            fetch_binance_klines("BTCUSDT")


if __name__ == "__main__":
    unittest.main()
