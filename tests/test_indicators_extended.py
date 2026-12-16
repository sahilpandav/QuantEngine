import math
import statistics
import unittest
from datetime import datetime, timedelta, timezone

from quantengine import (Candle, average_true_range, bollinger_bands,
                         donchian_channels, exponential_moving_average,
                         moving_average_convergence_divergence, rate_of_change,
                         relative_strength_index, rolling_volatility,
                         rolling_z_score)


def candles(highs: list[float], lows: list[float], closes: list[float]) -> list[Candle]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [Candle(start + timedelta(days=i), close, high, low, close, 1)
            for i, (high, low, close) in enumerate(zip(highs, lows, closes))]


class TrendAndMomentumTests(unittest.TestCase):
    def test_ema_sma_seed_and_recursive_values(self) -> None:
        self.assertEqual(exponential_moving_average([10, 11, 12, 13], 3),
                         [None, None, 11, 12])
        self.assertEqual(exponential_moving_average([10], 2), [None])
        self.assertEqual(exponential_moving_average([], 2), [])
        self.assertEqual(exponential_moving_average([10, 11], 1), [10, 11])

    def test_wilder_rsi_gain_loss_and_flat_cases(self) -> None:
        values = relative_strength_index([10, 11, 12, 11, 13], 2)
        self.assertEqual(values[:2], [None, None])
        self.assertAlmostEqual(values[2], 100)
        self.assertAlmostEqual(values[3], 50)
        self.assertAlmostEqual(values[4], 100 - 100 / 6)
        self.assertEqual(relative_strength_index([10, 10, 10], 2), [None, None, 50])
        self.assertEqual(relative_strength_index([10, 9, 8], 2), [None, None, 0])

    def test_macd_line_signal_and_histogram_alignment(self) -> None:
        result = moving_average_convergence_divergence([10, 11, 12, 13, 14], 2, 3, 2)
        self.assertEqual(result.line[:2], [None, None])
        self.assertAlmostEqual(result.line[2], 0.5)
        self.assertAlmostEqual(result.line[3], 0.5)
        self.assertEqual(result.signal[:3], [None, None, None])
        self.assertAlmostEqual(result.signal[3], 0.5)
        self.assertAlmostEqual(result.histogram[3], 0)
        self.assertEqual(len(result.line), len(result.signal))
        self.assertEqual(len(result.line), len(result.histogram))

    def test_rate_of_change_is_fractional_and_requires_prior_price(self) -> None:
        result = rate_of_change([10, 11, 12], 2)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], 0.2)
        self.assertEqual(rate_of_change([10], 2), [None])


class VolatilityAndChannelTests(unittest.TestCase):
    def test_indicators_do_not_change_past_values_when_future_data_arrives(self) -> None:
        prices = [10, 11, 12, 11, 13, 14]
        bars = candles([11, 12, 13, 12, 14, 15], [9, 10, 11, 10, 12, 13], prices)
        price_indicators = (
            lambda values: exponential_moving_average(values, 2),
            lambda values: relative_strength_index(values, 2),
            lambda values: bollinger_bands(values, 2).upper,
            lambda values: moving_average_convergence_divergence(values, 2, 3, 2).histogram,
            lambda values: rolling_volatility(values, 2, periods_per_year=4),
            lambda values: rolling_z_score(values, 2),
            lambda values: rate_of_change(values, 2),
        )
        for indicator in price_indicators:
            with self.subTest(indicator=indicator):
                self.assertEqual(indicator(prices[:5]), indicator(prices)[:5])
        self.assertEqual(average_true_range(bars[:5], 2), average_true_range(bars, 2)[:5])
        self.assertEqual(donchian_channels(bars[:5], 2).upper,
                         donchian_channels(bars, 2).upper[:5])

    def test_atr_includes_gap_and_uses_wilder_smoothing(self) -> None:
        bars = candles([11, 14, 15], [9, 12, 13], [10, 13, 14])
        # True ranges are 2, 4 (gap above prior close), and 2.
        result = average_true_range(bars, 2)
        self.assertEqual(result[0], None)
        self.assertAlmostEqual(result[1], 3)
        self.assertAlmostEqual(result[2], 2.5)

    def test_bollinger_uses_population_price_dispersion(self) -> None:
        bands = bollinger_bands([1, 2, 3], 3)
        self.assertEqual(bands.middle, [None, None, 2])
        self.assertEqual(bands.upper[:2], [None, None])
        self.assertAlmostEqual(bands.upper[2], 2 + 2 * statistics.pstdev([1, 2, 3]))
        self.assertAlmostEqual(bands.lower[2], 2 - 2 * math.sqrt(2 / 3))

    def test_rolling_volatility_uses_returns_and_explicit_frequency(self) -> None:
        result = rolling_volatility([100, 101, 103.02], 2, periods_per_year=4)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], statistics.stdev([0.01, 0.02]) * 2)
        self.assertEqual(rolling_volatility([], 2, periods_per_year=4), [])

    def test_rolling_z_score_is_causal_and_undefined_when_flat(self) -> None:
        result = rolling_z_score([1, 2, 3], 3)
        self.assertEqual(result[:2], [None, None])
        self.assertAlmostEqual(result[2], 1 / statistics.pstdev([1, 2, 3]))
        self.assertEqual(rolling_z_score([2, 2, 2], 2), [None, None, None])

    def test_donchian_includes_current_candle(self) -> None:
        bars = candles([11, 12, 10], [9, 8, 7], [10, 11, 9])
        channels = donchian_channels(bars, 2)
        self.assertEqual(channels.upper, [None, 12, 12])
        self.assertEqual(channels.lower, [None, 8, 7])

    def test_parameter_and_data_validation(self) -> None:
        invalid = candles([11], [9], [10])
        invalid[0] = Candle(invalid[0].timestamp, 10, 8, 9, 10, 1)
        operations = (
            lambda: exponential_moving_average([10], True),
            lambda: relative_strength_index([10, math.nan], 2),
            lambda: average_true_range(invalid, 2),
            lambda: bollinger_bands([1, 2], 2, deviations=-1),
            lambda: moving_average_convergence_divergence([1, 2], 3, 2, 1),
            lambda: rolling_volatility([1, 2], 1, periods_per_year=252),
            lambda: rolling_volatility([1, 2], 2, periods_per_year=0),
            lambda: rolling_z_score([1, math.inf], 2),
            lambda: rate_of_change([0, 1], 1),
            lambda: donchian_channels(invalid, 2),
        )
        for operation in operations:
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                operation()


if __name__ == "__main__":
    unittest.main()
