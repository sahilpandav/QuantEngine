import math
import unittest
from datetime import datetime, timedelta, timezone

from quantengine import Candle, breakout_signal, moving_average_signal, simple_moving_average


class SimpleMovingAverageTests(unittest.TestCase):
    def test_aligns_results_and_uses_only_current_and_earlier_prices(self) -> None:
        prices = [10, 20, 30, 40]
        self.assertEqual(simple_moving_average(prices, 3), [None, None, 20, 30])

    def test_short_series_and_single_price_window(self) -> None:
        self.assertEqual(simple_moving_average([], 3), [])
        self.assertEqual(simple_moving_average([10, 20], 3), [None, None])
        self.assertEqual(simple_moving_average((price for price in [10, 20]), 1), [10, 20])

    def test_rejects_invalid_windows_and_prices(self) -> None:
        for window in (0, -1, 1.5, True):
            with self.subTest(window=window), self.assertRaises(ValueError):
                simple_moving_average([10, 20], window)
        for price in (0, -1, math.nan, math.inf):
            with self.subTest(price=price), self.assertRaises(ValueError):
                simple_moving_average([10, price], 2)


class MovingAverageSignalTests(unittest.TestCase):
    def test_signal_switches_between_flat_and_long(self) -> None:
        prices = [10, 10, 10, 20, 30, 20, 10]
        self.assertEqual(
            moving_average_signal(prices, short_window=2, long_window=3),
            [None, None, 0, 1, 1, 1, 0],
        )

    def test_short_history_and_iterable_input(self) -> None:
        self.assertEqual(moving_average_signal([], 2, 3), [])
        self.assertEqual(
            moving_average_signal((price for price in [10, 20]), 2, 3),
            [None, None],
        )

    def test_rejects_invalid_windows_and_prices(self) -> None:
        for short, long in ((0, 3), (2, 2), (3, 2), (True, 3), (1, 3.0)):
            with self.subTest(short=short, long=long), self.assertRaises(ValueError):
                moving_average_signal([10, 20, 30], short, long)
        with self.assertRaises(ValueError):
            moving_average_signal([10, math.nan, 30], 2, 3)


class BreakoutSignalTests(unittest.TestCase):
    def test_uses_only_prior_highs_and_lows_then_holds_state(self) -> None:
        highs = [10, 11, 12, 12, 13, 13]
        lows = [9, 10, 11, 10, 10, 8]
        closes = [9.5, 10.5, 11.5, 11, 12.5, 8.5]
        start = datetime(2025, 1, 1, tzinfo=timezone.utc)
        candles = [Candle(start + timedelta(days=i), close, high, low, close, 1)
                   for i, (high, low, close) in enumerate(zip(highs, lows, closes))]

        self.assertEqual(breakout_signal(candles, 2), [None, None, 1, 1, 1, 0])
        self.assertEqual(breakout_signal(iter(candles[:4]), 2), [None, None, 1, 1])
        self.assertEqual(breakout_signal(candles, 8), [None] * len(candles))

    def test_rejects_invalid_lookback_and_prices(self) -> None:
        for lookback in (0, -1, True, 1.5):
            with self.subTest(lookback=lookback), self.assertRaises(ValueError):
                breakout_signal([], lookback)
        invalid = Candle(datetime(2025, 1, 1, tzinfo=timezone.utc),
                         10, math.nan, 9, 10, 1)
        with self.assertRaises(ValueError):
            breakout_signal([invalid], 2)
