import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from quantengine import (BinanceHistoryProvider, BinanceRecentProvider, CsvProvider,
                         MarketDataProvider, backtest_long_flat, moving_average_signal,
                         summarize_candles)


class ProviderInterfaceTests(unittest.TestCase):
    def test_csv_and_binance_sources_feed_the_same_backtest(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples/sample_prices.csv"
        csv_provider = CsvProvider(sample)
        expected_candles = csv_provider.load()

        with patch("quantengine.providers.fetch_binance_klines",
                   return_value=expected_candles) as fetch:
            providers: list[MarketDataProvider] = [
                csv_provider, BinanceRecentProvider("BTCUSDT", "1d", 8),
            ]
            final_equities = []
            loaded_candles = []
            for provider in providers:
                candles = provider.load()
                loaded_candles.append(candles)
                signals = moving_average_signal([candle.close for candle in candles], 2, 3)
                final_equities.append(backtest_long_flat(candles, signals).equity[-1])

        self.assertEqual(final_equities, [500.0, 500.0])
        fetch.assert_called_once_with("BTCUSDT", "1d", 8)
        self.assertEqual(summarize_candles(loaded_candles[0]).content_sha256,
                         summarize_candles(loaded_candles[1]).content_sha256)
        csv_request = csv_provider.describe_request()
        binance_request = providers[1].describe_request()
        self.assertEqual(csv_request.source, "csv")
        self.assertEqual(csv_request.to_dict()["parameters"]["path"], str(sample))
        self.assertEqual(csv_request.price_adjustment, "unknown")
        self.assertEqual(binance_request.source, "binance_spot")
        self.assertEqual(binance_request.to_dict()["parameters"]["limit"], "8")
        self.assertNotEqual(csv_provider.describe_request(),
                            providers[1].describe_request())

    def test_history_provider_uses_requested_cache_and_refresh(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 2, 1, tzinfo=timezone.utc)
        provider = BinanceHistoryProvider("BTCUSDT", "1d", start, end, "data/cache", True)

        with patch("quantengine.providers.cached_binance_history", return_value=[]) as cache:
            self.assertEqual(provider.load(), [])
        cache.assert_called_once_with("BTCUSDT", "1d", start, end,
                                      "data/cache", refresh=True)
        request = provider.describe_request().to_dict()
        self.assertEqual(request["parameters"]["start_utc"],
                         "2024-01-01T00:00:00+00:00")
        self.assertEqual(request["parameters"]["end_utc"],
                         "2024-02-01T00:00:00+00:00")
        self.assertEqual(request["parameters"]["refresh_requested"], "true")
        self.assertEqual(request["price_adjustment"], "raw_spot_ohlcv")

        offset = timezone(timedelta(hours=5, minutes=30))
        same_request = BinanceHistoryProvider(
            "BTCUSDT", "1d", start.astimezone(offset), end.astimezone(offset),
            "data/cache", True,
        )
        self.assertEqual(same_request.describe_request(), provider.describe_request())

    def test_refresh_requires_a_cache(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 2, 1, tzinfo=timezone.utc)
        provider = BinanceHistoryProvider("BTCUSDT", "1d", start, end, refresh=True)
        with self.assertRaisesRegex(ValueError, "refresh requires"):
            provider.load()
        naive = BinanceHistoryProvider("BTCUSDT", "1d", datetime(2024, 1, 1), end)
        with self.assertRaisesRegex(ValueError, "timezone"):
            naive.describe_request()


if __name__ == "__main__":
    unittest.main()
