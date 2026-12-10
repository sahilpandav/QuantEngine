import json
import unittest
from unittest.mock import patch

from quantengine import fetch_binance_klines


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
