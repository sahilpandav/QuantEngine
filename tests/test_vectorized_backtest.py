import math
import random
import unittest
from datetime import datetime, timedelta, timezone

from quantengine import (Candle, backtest_long_flat,
                         backtest_long_flat_vectorized, moving_average_signal)


def candles_from_prices(opens: list[float], closes: list[float]) -> list[Candle]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [Candle(start + timedelta(days=i), opened, max(opened, closed),
                   min(opened, closed), closed, 100)
            for i, (opened, closed) in enumerate(zip(opens, closes))]


class VectorizedBacktestTests(unittest.TestCase):
    def test_moving_average_reference_strategy(self) -> None:
        closes = [100, 99, 98, 97, 105, 110, 108, 95]
        candles = candles_from_prices(closes, closes)
        signals = moving_average_signal(closes, 2, 3)
        actual = backtest_long_flat_vectorized(candles, signals, fee_rate=0.001)
        expected = backtest_long_flat(candles, signals, fee_rate=0.001)
        self.assertEqual(actual.positions,
                         [int(snapshot.units > 0) for snapshot in expected.snapshots])
        for got, wanted in zip(actual.equity, expected.equity):
            self.assertAlmostEqual(got, wanted)

    def test_hand_calculated_entry_gap_exit_and_fees(self) -> None:
        candles = candles_from_prices([100, 120, 90, 80], [100, 130, 100, 85])
        result = backtest_long_flat_vectorized(
            candles, [1, 0, None, 1], initial_cash=1000, fee_rate=0.01,
        )
        entry_equity = 1000 / 1.01 * 130 / 120
        exit_equity = 1000 / 1.01 * 90 / 120 * 0.99
        self.assertEqual(result.positions, [0, 1, 0, 0])
        self.assertEqual(result.turnover, [0, 1, 1, 0])
        self.assertAlmostEqual(result.equity[0], 1000)
        self.assertAlmostEqual(result.equity[1], entry_equity)
        self.assertAlmostEqual(result.equity[2], exit_equity)
        self.assertAlmostEqual(result.equity[3], exit_equity)
        self.assertAlmostEqual(result.gross_returns[1], 130 / 120 - 1)
        self.assertAlmostEqual(result.gross_returns[2], 90 / 130 - 1)
        self.assertAlmostEqual(result.fee_factors[1], 1 / 1.01)
        self.assertAlmostEqual(result.fee_factors[2], 0.99)
        self.assertAlmostEqual(result.gross_equity[-1], 1000 * 90 / 120)

    def test_matches_loop_across_deterministic_paths(self) -> None:
        rng = random.Random(31)
        for length in (0, 1, 2, 30, 300):
            opens = [rng.uniform(50, 150) for _ in range(length)]
            closes = [opened * rng.uniform(0.8, 1.2) for opened in opens]
            candles = candles_from_prices(opens, closes)
            signals = [rng.choice([None, 0, 1]) for _ in range(length)]
            for fee_rate in (0, 0.001, 0.02):
                with self.subTest(length=length, fee_rate=fee_rate):
                    expected = backtest_long_flat(candles, signals, fee_rate=fee_rate)
                    actual = backtest_long_flat_vectorized(
                        candles, signals, fee_rate=fee_rate,
                    )
                    self.assertEqual(len(actual.equity), length)
                    for got, wanted in zip(actual.equity, expected.equity):
                        self.assertAlmostEqual(got, wanted, delta=1e-8 * max(1, wanted))
                    self.assertEqual(actual.positions,
                                     [int(snapshot.units > 0) for snapshot in expected.snapshots])
                    self.assertEqual(sum(actual.turnover), len(expected.trades))

    def test_prefix_cannot_change_from_future_signals_or_prices(self) -> None:
        first = candles_from_prices([100, 110, 120], [105, 115, 125])
        later = candles_from_prices([100, 110, 120, 130, 140],
                                    [105, 115, 125, 135, 145])
        prefix = backtest_long_flat_vectorized(first, [1, None, 0])
        full = backtest_long_flat_vectorized(later, [1, None, 0, 1, 0])
        self.assertEqual(prefix.positions, full.positions[:3])
        self.assertEqual(prefix.equity, full.equity[:3])

    def test_empty_and_invalid_inputs(self) -> None:
        empty = backtest_long_flat_vectorized([], [])
        self.assertEqual(empty.equity, [])
        self.assertEqual(empty.positions, [])
        candles = candles_from_prices([100, 110], [105, 115])
        for kwargs in ({"initial_cash": 0}, {"initial_cash": math.inf},
                       {"fee_rate": -0.01}, {"fee_rate": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                backtest_long_flat_vectorized(candles, [None, 1], **kwargs)
        for signals in ([1], [True, 0], [2, 0]):
            with self.subTest(signals=signals), self.assertRaises(ValueError):
                backtest_long_flat_vectorized(candles, signals)
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            backtest_long_flat_vectorized(list(reversed(candles)), [None, 1])
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            backtest_long_flat_vectorized(candles_from_prices([0], [1]), [None])
