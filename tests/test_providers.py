import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from quantengine import (BinanceHistoryProvider, BinanceRecentProvider, CsvProvider,
                         MarketDataProvider, backtest_long_flat, moving_average_signal)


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
            for provider in providers:
                candles = provider.load()
                signals = moving_average_signal([candle.close for candle in candles], 2, 3)
                final_equities.append(backtest_long_flat(candles, signals).equity[-1])

        self.assertEqual(final_equities, [500.0, 500.0])
        fetch.assert_called_once_with("BTCUSDT", "1d", 8)

    def test_history_provider_uses_requested_cache_and_refresh(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 2, 1, tzinfo=timezone.utc)
        provider = BinanceHistoryProvider("BTCUSDT", "1d", start, end, "data/cache", True)

        with patch("quantengine.providers.cached_binance_history", return_value=[]) as cache:
            self.assertEqual(provider.load(), [])
        cache.assert_called_once_with("BTCUSDT", "1d", start, end,
                                      "data/cache", refresh=True)

    def test_refresh_requires_a_cache(self) -> None:
        start = datetime(2024, 1, 1, tzinfo=timezone.utc)
        end = datetime(2024, 2, 1, tzinfo=timezone.utc)
        provider = BinanceHistoryProvider("BTCUSDT", "1d", start, end, refresh=True)
        with self.assertRaisesRegex(ValueError, "refresh requires"):
            provider.load()


if __name__ == "__main__":
    unittest.main()
