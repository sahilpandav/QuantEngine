import unittest
from datetime import datetime, timezone

from quantengine import (Candle, ExecutionConfig, ExecutionSimulator,
                         OrderManager)


def candle(opened: float, high: float, low: float, close: float,
           volume: float = 100) -> Candle:
    return Candle(datetime(2025, 1, 2, tzinfo=timezone.utc), opened, high,
                  low, close, volume)


class OrderTests(unittest.TestCase):
    def test_market_fill_costs_delay_and_lifecycle(self) -> None:
        manager = OrderManager()
        order = manager.create("AAA", "buy", 10)
        simulator = ExecutionSimulator(ExecutionConfig(
            commission_rate=0.01, fixed_commission=1,
            slippage_rate=0.001, spread_rate=0.002, delay_bars=1,
        ))
        manager.submit(order.id, 0, simulator.config.delay_bars)
        bar = candle(100, 105, 95, 102)
        self.assertIsNone(simulator.process(manager, order.id, bar, 1,
                                            cash=2000, held_units=0))
        fill = simulator.process(manager, order.id, bar, 2,
                                 cash=2000, held_units=0)
        self.assertIsNotNone(fill)
        self.assertAlmostEqual(fill.price, 100.2)
        self.assertAlmostEqual(fill.fee, 10 * 100.2 * 0.01 + 1)
        self.assertEqual(order.status, "filled")
        self.assertEqual(order.history,
                         ["created", "submitted", "accepted", "filled"])

    def test_partial_fill_and_cancellation(self) -> None:
        manager = OrderManager()
        order = manager.create("AAA", "buy", 10)
        manager.submit(order.id, 0)
        simulator = ExecutionSimulator(ExecutionConfig(max_participation=0.25))
        bar = candle(100, 100, 100, 100, volume=20)
        first = simulator.process(manager, order.id, bar, 1, cash=1000,
                                  held_units=0)
        self.assertEqual(first.quantity, 5)
        self.assertEqual(order.status, "partially_filled")
        second = simulator.process(manager, order.id, bar, 2, cash=500,
                                   held_units=5)
        self.assertEqual(second.quantity, 5)
        self.assertEqual(order.status, "filled")
        with self.assertRaises(ValueError):
            manager.cancel(order.id)
        other = manager.create("AAA", "sell", 2)
        manager.submit(other.id, 2)
        manager.cancel(other.id)
        self.assertEqual(other.status, "cancelled")
        self.assertIsNone(simulator.process(manager, other.id, bar, 3,
                                            cash=0, held_units=10))

    def test_limit_stop_and_gap_rules(self) -> None:
        manager = OrderManager()
        simulator = ExecutionSimulator()
        buy_limit = manager.create("AAA", "buy", 1, "limit", limit_price=95)
        manager.submit(buy_limit.id, 0)
        bar = candle(100, 105, 94, 99)
        fill = simulator.process(manager, buy_limit.id, bar, 1,
                                 cash=100, held_units=0)
        self.assertEqual(fill.price, 95)
        stop_loss = manager.create("AAA", "sell", 1, "stop_loss", stop_price=90)
        manager.submit(stop_loss.id, 0)
        gap = simulator.process(manager, stop_loss.id, candle(85, 95, 80, 92), 1,
                                cash=0, held_units=1)
        self.assertEqual(gap.price, 85)  # Gap cannot fill at the better stop level.
        take_profit = manager.create("AAA", "sell", 1, "take_profit", limit_price=110)
        manager.submit(take_profit.id, 0)
        self.assertIsNone(simulator.process(manager, take_profit.id, bar, 1,
                                            cash=0, held_units=1))
        touch = simulator.process(manager, take_profit.id, candle(100, 115, 99, 105), 2,
                                  cash=0, held_units=1)
        self.assertEqual(touch.price, 110)

    def test_rejections_and_limit_respected_after_slippage(self) -> None:
        manager = OrderManager()
        order = manager.create("AAA", "buy", 10)
        manager.submit(order.id, 0)
        simulator = ExecutionSimulator()
        self.assertIsNone(simulator.process(manager, order.id,
                                            candle(100, 100, 100, 100), 1,
                                            cash=500, held_units=0))
        self.assertEqual(order.status, "rejected")
        self.assertEqual(order.rejection_reason, "insufficient cash")
        limited = manager.create("AAA", "buy", 1, "limit", limit_price=100)
        manager.submit(limited.id, 0)
        costly = ExecutionSimulator(ExecutionConfig(slippage_rate=0.01))
        self.assertIsNone(costly.process(manager, limited.id,
                                          candle(100, 101, 99, 100), 1,
                                          cash=200, held_units=0))
        self.assertEqual(limited.status, "accepted")
        with self.assertRaises(ValueError):
            manager.create("AAA", "sell", 1, "stop_loss")
        with self.assertRaises(ValueError):
            ExecutionConfig(max_participation=0)


if __name__ == "__main__":
    unittest.main()
