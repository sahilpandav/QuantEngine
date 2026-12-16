import unittest
from datetime import datetime, timedelta, timezone

from quantengine import (Candle, create_strategy, list_strategies,
                         moving_average_signal, run_event_backtest)


def candles(closes: list[float]) -> list[Candle]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [Candle(start + timedelta(days=i), close, close, close, close, 10)
            for i, close in enumerate(closes)]


def signals(name: str, closes: list[float], **parameters: int | float) -> list[int | None]:
    strategy = create_strategy(name, **parameters)
    return [strategy.on_close(candle) for candle in candles(closes)]


class StrategyTests(unittest.TestCase):
    def test_registry_and_metadata(self) -> None:
        metadata = {item.name: item for item in list_strategies()}
        self.assertEqual(len(metadata), 9)
        self.assertEqual(metadata["moving_average_crossover"].required_indicators,
                         ("SMA",))
        parameter = metadata["moving_average_crossover"].parameters[0]
        self.assertEqual((parameter.name, parameter.kind, parameter.default),
                         ("short_window", "int", 5))

    def test_all_seven_strategies_on_small_paths(self) -> None:
        self.assertEqual(signals("buy_and_hold", [10, 11, 9]), [1, None, None])
        self.assertEqual(signals("moving_average_crossover", [1, 2, 3, 4, 1],
                                 short_window=2, long_window=3),
                         [None, None, 1, 1, 0])
        self.assertEqual(signals("trend_following", [1, 2, 3, 4, 1], window=3),
                         [None, None, 1, 1, 0])
        self.assertEqual(signals("mean_reversion", [10, 10, 10, 8, 10],
                                 window=3, entry_z=1, exit_z=0),
                         [None, None, None, 1, 0])
        self.assertEqual(signals("momentum", [100, 105, 110, 100],
                                 lookback=2, threshold=0.05),
                         [None, None, 1, 0])
        self.assertEqual(signals("price_breakout", [10, 10, 12, 8], lookback=2),
                         [None, None, 1, 0])
        self.assertEqual(signals("volatility_breakout", [10, 10, 12, 8],
                                 window=1, multiplier=1),
                         [None, None, 1, 0])

    def test_moving_average_matches_existing_signal_and_event_engine(self) -> None:
        closes = [1, 2, 3, 4, 1, 2, 3, 4]
        strategy = create_strategy("moving_average_crossover",
                                   short_window=2, long_window=3)
        expected = moving_average_signal(closes, 2, 3)
        self.assertEqual([strategy.on_close(candle) for candle in candles(closes)],
                         expected)
        result = run_event_backtest(candles(closes), strategy)
        self.assertEqual(len(result.equity), len(closes))
        self.assertEqual(len(strategy.history), len(closes))
        repeated = run_event_backtest(candles(closes), strategy)
        self.assertEqual(result.equity, repeated.equity)

    def test_validation_and_causal_prefix(self) -> None:
        for name, params in (("momentum", {"lookback": True}),
                             ("momentum", {"lookback": 0}),
                             ("momentum", {"threshold": float("nan")}),
                             ("moving_average_crossover",
                              {"short_window": 3, "long_window": 2}),
                             ("buy_and_hold", {"unknown": 1})):
            with self.subTest(name=name, params=params), self.assertRaises(ValueError):
                create_strategy(name, **params)
        with self.assertRaisesRegex(ValueError, "unknown strategy"):
            create_strategy("missing")
        prefix = signals("momentum", [100, 105, 110], lookback=2)
        full = signals("momentum", [100, 105, 110, 1], lookback=2)
        self.assertEqual(prefix, full[:3])


if __name__ == "__main__":
    unittest.main()
