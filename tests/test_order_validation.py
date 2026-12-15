"""Invalid order messages must leave the lifecycle and filled units unchanged."""

import unittest
from dataclasses import replace
from datetime import UTC, datetime
from math import inf, nan

from quantengine import (
    Candle,
    ExecutionFill,
    ExecutionSimulator,
    OrderManager,
    Portfolio,
)


class OrderValidationTests(unittest.TestCase):
    def test_invalid_quantity_does_not_create_order(self) -> None:
        manager = OrderManager()
        for quantity in (0, -1, inf, nan, True):
            with self.subTest(quantity=quantity), self.assertRaises(ValueError):
                manager.create("A", "buy", quantity)
        self.assertFalse(manager.orders)

    def test_invalid_fill_cannot_complete_or_corrupt_partial_order(self) -> None:
        fill = ExecutionFill(
            1, "A", datetime(2025, 1, 2, tzinfo=UTC), "buy", 1, 10, 10, 0
        )
        for invalid in (
            replace(fill, symbol="B"),
            replace(fill, side="sell"),
            replace(fill, quantity=nan),
            replace(fill, quantity=inf),
            replace(fill, quantity=True),
            replace(fill, quantity=0),
            replace(fill, quantity=-1),
            replace(fill, quantity=3),
            replace(fill, quantity=2.0000000000001),
            replace(fill, price=0),
            replace(fill, base_price=nan),
            replace(fill, fee=-1),
        ):
            with self.subTest(fill=invalid):
                manager = OrderManager()
                order = manager.create("A", "buy", 3)
                manager.submit(order.id, 0)
                manager.record_fill(fill)
                history = order.history.copy()
                with self.assertRaises(ValueError):
                    manager.record_fill(invalid)
                self.assertEqual(order.history, history)
                self.assertEqual(order.remaining, 2)
                manager.record_fill(replace(fill, quantity=2))
                self.assertEqual(order.status, "filled")

    def test_completion_tolerance_scales_with_order_size(self) -> None:
        for size, first, last in [(0.3, 0.1, 0.2), (3e-13, 1e-13, 2e-13)]:
            with self.subTest(size=size):
                manager = OrderManager()
                order = manager.create("A", "buy", size)
                manager.submit(order.id, 0)
                fill = ExecutionFill(
                    order.id,
                    "A",
                    datetime(2025, 1, 2, tzinfo=UTC),
                    "buy",
                    first,
                    10,
                    10,
                    0,
                )
                manager.record_fill(fill)
                self.assertEqual(order.status, "partially_filled")
                manager.record_fill(replace(fill, quantity=last))
                self.assertEqual(order.status, "filled")
                self.assertEqual(order.remaining, 0)

    def test_tiny_sale_cannot_exceed_the_actual_holding(self) -> None:
        stamp = datetime(2025, 1, 2, tzinfo=UTC)
        portfolio = Portfolio(100)
        entry = ExecutionFill(1, "A", stamp, "buy", 1e-13, 1e14, 1e14, 0)
        portfolio.apply_fill(entry)
        manager = OrderManager()
        order = manager.create("A", "sell", 2e-13)
        manager.submit(order.id, 0)
        bar = Candle(stamp, 1e14, 1e14, 1e14, 1e14, 1)
        self.assertIsNone(
            ExecutionSimulator().process(
                manager,
                order.id,
                bar,
                1,
                cash=portfolio.cash,
                held_units=entry.quantity,
            )
        )
        self.assertEqual(order.rejection_reason, "insufficient units")
        with self.assertRaisesRegex(ValueError, "insufficient units"):
            portfolio.apply_fill(replace(entry, side="sell", quantity=2e-13))
        self.assertEqual(portfolio.cash, 90)
        self.assertEqual(portfolio.positions["A"].quantity, entry.quantity)

    def test_invalid_fill_does_not_change_portfolio(self) -> None:
        portfolio = Portfolio(100)
        fill = ExecutionFill(
            1, "A", datetime(2025, 1, 2, tzinfo=UTC), "buy", 1, nan, 10, 1
        )
        with self.assertRaises(ValueError):
            portfolio.apply_fill(fill)
        self.assertEqual(portfolio.cash, 100)
        self.assertEqual(portfolio.total_fees, 0)
        self.assertFalse(portfolio.positions)
