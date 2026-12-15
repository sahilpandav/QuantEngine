import unittest
from importlib.util import find_spec

import numpy as np

from quantengine.acceleration import drawdown_array
from quantengine.performance import drawdown_series
from quantengine.strategies import create_strategy
from tests.test_phase7_strategies import candles


class AccelerationTests(unittest.TestCase):
    def check_paths(self, engine):
        for prices in (
            [],
            [100, 120, 90, 0, 140],
            np.random.default_rng(42).uniform(0.01, 100, 2000)[::2],
        ):
            values = np.asarray(prices, dtype=float)
            before = values.copy()
            result = drawdown_array(values, engine=engine)
            np.testing.assert_array_equal(result, drawdown_series(before.tolist()))
            np.testing.assert_array_equal(values, before)
        for invalid in ([0], [1, -1], [1, np.nan], [np.inf], [[1, 2]]):
            with self.assertRaises(ValueError):
                drawdown_array(invalid, engine=engine)

    def test_numpy(self):
        self.check_paths("numpy")

    @unittest.skipUnless(find_spec("numba"), "optional performance extra")
    def test_numba(self):
        self.check_paths("numba")

    def test_strategies_match_full_history_reference(self):
        prices = np.random.default_rng(98).uniform(2, 30, 500).tolist()
        for name in ("moving_average_crossover", "trend_following", "mean_reversion"):
            fast = create_strategy(name)
            reference = create_strategy(name)
            reference.closes = lambda window: [b.close for b in reference.history][
                -window:
            ]
            for candle in candles(prices):
                self.assertEqual(fast.on_close(candle), reference.on_close(candle))
