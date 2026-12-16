import unittest
from datetime import datetime, timedelta, timezone

from quantengine import (BuyAndHold, Candle, ExecutionConfig, ExecutionFill,
                         Portfolio, run_portfolio_backtest)


START = datetime(2025, 1, 1, tzinfo=timezone.utc)


def fill(symbol: str, side: str, quantity: float, price: float,
         fee: float) -> ExecutionFill:
    return ExecutionFill(1, symbol, START, side, quantity, price, price, fee)


def bar(day: int, price: float, volume: float = 100) -> Candle:
    return Candle(START + timedelta(days=day), price, price, price, price, volume)


class PortfolioTests(unittest.TestCase):
    def test_partial_sale_cost_basis_and_pnl_reconcile(self) -> None:
        portfolio = Portfolio(1000)
        portfolio.apply_fill(fill("AAA", "buy", 2, 100, 1))
        first = portfolio.mark_to_market(START, {"AAA": 110})
        self.assertAlmostEqual(first.cash, 799)
        self.assertAlmostEqual(first.market_value, 220)
        self.assertAlmostEqual(first.equity, 1019)
        self.assertAlmostEqual(first.unrealized_pnl, 19)
        portfolio.apply_fill(fill("AAA", "sell", 1, 120, 1))
        second = portfolio.mark_to_market(START + timedelta(days=1), {"AAA": 120})
        self.assertAlmostEqual(second.cash, 918)
        self.assertAlmostEqual(second.equity, 1038)
        self.assertAlmostEqual(second.realized_pnl, 18.5)
        self.assertAlmostEqual(second.unrealized_pnl, 19.5)
        self.assertAlmostEqual(portfolio.positions["AAA"].cost_basis, 100.5)
        self.assertAlmostEqual(portfolio.positions["AAA"].average_entry_price, 100)
        self.assertAlmostEqual(portfolio.total_fees, 2)
        self.assertAlmostEqual(second.realized_pnl + second.unrealized_pnl,
                               second.equity - 1000)

    def test_multiple_assets_and_stale_mark(self) -> None:
        portfolio = Portfolio(1000)
        portfolio.apply_fill(fill("AAA", "buy", 2, 100, 1))
        portfolio.apply_fill(fill("BBB", "buy", 1, 50, 0.5))
        first = portfolio.mark_to_market(START, {"AAA": 110, "BBB": 60})
        self.assertAlmostEqual(first.cash, 748.5)
        self.assertAlmostEqual(first.equity, 1028.5)
        self.assertAlmostEqual(first.exposure, 280 / 1028.5)
        self.assertAlmostEqual(first.allocations["AAA"], 220 / 1028.5)
        second = portfolio.mark_to_market(START + timedelta(days=1), {"AAA": 120})
        self.assertAlmostEqual(second.equity, 1048.5)
        self.assertEqual(second.stale_marks, ("BBB",))
        with self.assertRaisesRegex(ValueError, "insufficient units"):
            portfolio.apply_fill(fill("BBB", "sell", 2, 60, 0))

    def test_chronological_multi_asset_runner(self) -> None:
        data = {"AAA": [bar(0, 100), bar(1, 100), bar(2, 110), bar(3, 120)],
                "BBB": [bar(0, 50), bar(2, 50)]}
        result = run_portfolio_backtest(
            data, {"AAA": BuyAndHold(), "BBB": BuyAndHold()},
            execution=ExecutionConfig(),
        )
        self.assertEqual([order.status for order in result.orders], ["filled", "filled"])
        self.assertEqual([fill.symbol for fill in result.fills], ["AAA", "BBB"])
        self.assertEqual([snapshot.timestamp for snapshot in result.snapshots],
                         [START + timedelta(days=day) for day in range(4)])
        self.assertAlmostEqual(result.snapshots[-1].equity, 1100)
        self.assertEqual(result.snapshots[-1].stale_marks, ("BBB",))
        self.assertAlmostEqual(result.portfolio.positions["AAA"].quantity, 5)
        self.assertAlmostEqual(result.portfolio.positions["BBB"].quantity, 10)

    def test_runner_costs_and_prefix(self) -> None:
        data = {"AAA": [bar(0, 100), bar(1, 100), bar(2, 110)]}
        config = ExecutionConfig(commission_rate=0.01)
        first = run_portfolio_backtest(
            {"AAA": data["AAA"][:2]}, {"AAA": BuyAndHold()}, execution=config,
        )
        full = run_portfolio_backtest(data, {"AAA": BuyAndHold()}, execution=config)
        self.assertEqual([item.equity for item in first.snapshots],
                         [item.equity for item in full.snapshots[:2]])
        self.assertAlmostEqual(full.snapshots[1].equity, 1000 / 1.01)
        self.assertAlmostEqual(full.snapshots[-1].equity, 1100 / 1.01)
        self.assertAlmostEqual(full.portfolio.total_fees, 1000 / 1.01 * 0.01)

    def test_open_fill_uses_prior_known_volume(self) -> None:
        data = {"AAA": [bar(0, 100, volume=2), bar(1, 100, volume=100)]}
        result = run_portfolio_backtest(
            data, {"AAA": BuyAndHold()},
            execution=ExecutionConfig(max_participation=0.5),
        )
        self.assertEqual(len(result.fills), 1)
        self.assertEqual(result.fills[0].quantity, 1)
        self.assertEqual(result.orders[0].history[-2:], ["partially_filled", "expired"])
        self.assertAlmostEqual(result.snapshots[-1].equity, 1000)

    def test_rejects_missing_symbols_and_marks(self) -> None:
        with self.assertRaises(ValueError):
            run_portfolio_backtest({}, {})
        with self.assertRaises(ValueError):
            run_portfolio_backtest({"AAA": [bar(0, 100)]}, {"BBB": BuyAndHold()})
        portfolio = Portfolio(1000)
        portfolio.apply_fill(fill("AAA", "buy", 1, 100, 0))
        with self.assertRaisesRegex(ValueError, "missing marks"):
            portfolio.mark_to_market(START, {})


if __name__ == "__main__":
    unittest.main()
