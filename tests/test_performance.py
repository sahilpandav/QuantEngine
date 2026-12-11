import math
import unittest

from quantengine import drawdown_series, maximum_drawdown


class DrawdownTests(unittest.TestCase):
    def test_tracks_peak_and_recovery(self) -> None:
        equity = [100, 120, 90, 130, 104]
        result = drawdown_series(equity)
        for actual, expected in zip(result, [0, 0, -0.25, 0, -0.2]):
            self.assertAlmostEqual(actual, expected)
        self.assertAlmostEqual(maximum_drawdown(equity), 0.25)

    def test_accepts_generator_and_total_loss(self) -> None:
        self.assertEqual(drawdown_series(value for value in [100, 0, 50]),
                         [0, -1, -0.5])
        self.assertEqual(maximum_drawdown([100, 0, 50]), 1)
        self.assertEqual(drawdown_series([]), [])
        with self.assertRaises(ValueError):
            maximum_drawdown([])

    def test_rejects_invalid_equity(self) -> None:
        for equity in ([0, 100], [-1, 100], [math.inf, 100],
                       [100, -1], [100, math.nan]):
            with self.subTest(equity=equity), self.assertRaises(ValueError):
                drawdown_series(equity)
