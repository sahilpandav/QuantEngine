import math
import unittest

from quantengine import simple_moving_average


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
