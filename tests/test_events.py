import unittest
from datetime import datetime, timedelta, timezone

from quantengine import (Candle, HistoricalDataHandler, MarketEvent,
                         StrategyHandler, backtest_long_flat, run_event_backtest)


def make_candles(opens: list[float], closes: list[float]) -> list[Candle]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [Candle(start + timedelta(days=i), opened, max(opened, closed),
                   min(opened, closed), closed, 10)
            for i, (opened, closed) in enumerate(zip(opens, closes))]


class SequenceStrategy(StrategyHandler):
    def __init__(self, signals: list[int | None]) -> None:
        self.signals = signals
        self.seen: list[float] = []

    def reset(self) -> None:
        self.seen = []

    def on_close(self, candle: Candle) -> int | None:
        self.seen.append(candle.close)
        return self.signals[len(self.seen) - 1]


class EventTests(unittest.TestCase):
    def test_open_reveals_no_high_low_or_close(self) -> None:
        candles = make_candles([100, 120], [110, 130])
        events = list(HistoricalDataHandler(candles))
        self.assertEqual([event.stage for event in events],
                         ["open", "close", "open", "close"])
        self.assertIsNone(events[0].candle)
        self.assertEqual(events[0].price, 100)
        self.assertIs(events[1].candle, candles[0])

    def test_next_open_order_and_loop_parity(self) -> None:
        candles = make_candles([100, 120, 90, 80], [110, 130, 100, 85])
        signals = [1, 0, 1, None]
        strategy = SequenceStrategy(signals)
        actual = run_event_backtest(candles, strategy, fee_rate=0.01)
        expected = backtest_long_flat(candles, signals, fee_rate=0.01)
        self.assertEqual(strategy.seen, [110, 130, 100, 85])
        self.assertEqual(actual.positions, [0, 1, 0, 1])
        self.assertEqual([fill.side for fill in actual.fills], ["buy", "sell", "buy"])
        self.assertEqual([fill.timestamp for fill in actual.fills],
                         [candle.timestamp for candle in candles[1:]])
        for got, wanted in zip(actual.equity, expected.equity):
            self.assertAlmostEqual(got, wanted)
        self.assertIsInstance(actual.events[0], MarketEvent)
        self.assertEqual(actual.events[0].stage, "open")

    def test_reset_and_invalid_inputs(self) -> None:
        candles = make_candles([100, 120], [110, 130])
        strategy = SequenceStrategy([1, None])
        first = run_event_backtest(candles, strategy)
        second = run_event_backtest(candles, strategy)
        self.assertEqual(first.equity, second.equity)
        self.assertEqual(strategy.seen, [110, 130])
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            HistoricalDataHandler(list(reversed(candles)))
        with self.assertRaisesRegex(ValueError, "signals"):
            run_event_backtest(candles, SequenceStrategy([True, None]))
        with self.assertRaisesRegex(ValueError, "fee_rate"):
            run_event_backtest(candles, strategy, fee_rate=1)


if __name__ == "__main__":
    unittest.main()
