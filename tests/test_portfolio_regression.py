"""Fictional ledgers with expected cash flows calculated in docs/testing.md."""

import json
import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from quantengine import (
    ExecutionConfig,
    RiskConfig,
    analyze_portfolio,
    create_strategy,
    run_portfolio_backtest,
)
from quantengine.data import load_ohlcv_csv

FIXTURES = Path(__file__).with_name("fixtures")


class PortfolioRegressionTests(unittest.TestCase):
    def test_stop_gap_and_stale_holding(self) -> None:
        # Submit in reverse order to check deterministic same-open priority.
        bars = {
            "B": load_ohlcv_csv(FIXTURES / "open_holding.csv"),
            "A": load_ohlcv_csv(FIXTURES / "stop_gap.csv"),
        }
        run = run_portfolio_backtest(
            bars,
            {symbol: create_strategy("buy_and_hold") for symbol in bars},
            initial_cash=1000,
            risk=RiskConfig(sizing="fixed", fixed_units=2, stop_loss=0.1),
            execution=ExecutionConfig(fixed_commission=1, fixed_slippage=0.5),
        )
        self.assertEqual(
            [
                (f.timestamp.day, f.symbol, f.side, f.quantity, f.price, f.fee)
                for f in run.fills
            ],
            [
                (2, "A", "buy", 2, 10.5, 1),
                (2, "B", "buy", 2, 20.5, 1),
                (3, "A", "sell", 2, 5.5, 1),
            ],
        )
        self.assertEqual(
            [(d.timestamp, d.symbol, d.reason) for d in run.risk_decisions],
            [(datetime(2025, 1, 2, tzinfo=UTC), "A", "stop_loss")],
        )
        self.assertEqual(
            [
                (s.cash, s.market_value, s.equity, s.realized_pnl, s.unrealized_pnl)
                for s in run.snapshots
            ],
            [(1000, 0, 1000, 0, 0), (936, 60, 996, 0, -4), (946, 44, 990, -12, 2)],
        )
        self.assertEqual(run.snapshots[-1].stale_marks, ("B",))
        self.assertEqual(run.snapshots[-1].units, {"B": 2})
        report = analyze_portfolio(run, periods_per_year=365, benchmark="cash")
        self.assertEqual(report.trades.commissions, 3)
        self.assertEqual(report.trades.execution_drag, 3)
        self.assertEqual(report.trades.total_transaction_costs, 6)
        self.assertEqual(report.trades.asset_pnl, {"A": -12, "B": 2})
        self.assertEqual(report.trades.total_trades, 1)
        self.assertEqual(report.net_profit, -10)
        self.assertAlmostEqual(report.total_return, -0.01)
        self.assertAlmostEqual(report.max_drawdown, 0.01)
        self.assertIsNone(report.recovery_periods)

    def test_extreme_drop_then_recovery_keeps_open_units(self) -> None:
        bars = load_ohlcv_csv(FIXTURES / "stop_gap.csv")
        bars[1] = replace(bars[1], low=0.001, close=0.001)
        bars[2] = replace(bars[2], open=0.001, low=0.001, high=1000, close=1000)
        run = run_portfolio_backtest(
            {"A": bars}, {"A": create_strategy("buy_and_hold")}
        )
        # 100 units marked at 0.001 and then 1,000. No synthetic liquidation.
        self.assertEqual([s.equity for s in run.snapshots], [1000, 0.1, 100000])
        report = analyze_portfolio(run, periods_per_year=365)
        self.assertAlmostEqual(report.max_drawdown, 0.9999)
        self.assertEqual(report.recovery_periods, 1)
        self.assertEqual(report.total_return, 99)
        self.assertEqual(report.trades.total_trades, 0)
        self.assertEqual(report.trades.asset_pnl, {"A": 99000})
        self.assertIsNone(json.loads(report.to_json())["cagr"])  # Beyond float range.

    def test_partial_sale_preserves_small_but_valuable_holding(self) -> None:
        # Scale the price up and the units down. One unit here means 1e-13.
        bars = load_ohlcv_csv(FIXTURES / "stop_gap.csv")
        scaled = [
            replace(
                b,
                open=b.open * 1e13,
                high=b.high * 1e13,
                low=b.low * 1e13,
                close=b.close * 1e13,
                volume=1e-13 if i == 1 else 100,
            )
            for i, b in enumerate(bars)
        ]
        run = run_portfolio_backtest(
            {"A": scaled},
            {"A": create_strategy("buy_and_hold")},
            risk=RiskConfig(sizing="fixed", fixed_units=3e-13, stop_loss=0.1),
        )
        # Spend 30, recover 6 from one unit, mark two remaining units at 6 each.
        last = run.snapshots[-1]
        self.assertAlmostEqual(last.units["A"] / 1e-13, 2)
        self.assertAlmostEqual(last.cash, 976)
        self.assertAlmostEqual(last.market_value, 12)
        self.assertAlmostEqual(last.realized_pnl, -4)
        self.assertAlmostEqual(last.unrealized_pnl, -8)
        self.assertEqual(run.orders[-1].status, "expired")
        report = analyze_portfolio(run, periods_per_year=365)
        self.assertEqual(report.trades.total_trades, 0)
        self.assertAlmostEqual(report.trades.asset_pnl["A"], -12)

    def test_many_partial_sales_close_exactly_one_trade(self) -> None:
        first, trigger, exit_bar = load_ohlcv_csv(FIXTURES / "stop_gap.csv")
        for parts in (10, 50, 1000):
            with self.subTest(parts=parts):
                bars = [first, replace(trigger, volume=1 / parts)]
                bars.extend(
                    replace(
                        exit_bar,
                        timestamp=exit_bar.timestamp + timedelta(days=i),
                        volume=1 / parts,
                    )
                    for i in range(parts)
                )
                run = run_portfolio_backtest(
                    {"A": bars},
                    {"A": create_strategy("buy_and_hold")},
                    risk=RiskConfig(sizing="fixed", fixed_units=1, stop_loss=0.1),
                )
                # Buying at 10 and selling at 6 loses 4 regardless of fragmentation.
                self.assertEqual(run.orders[1].status, "filled")
                self.assertEqual(len(run.fills), parts + 1)
                self.assertFalse(run.snapshots[-1].units)
                self.assertAlmostEqual(run.snapshots[-1].cash, 996)
                report = analyze_portfolio(run, periods_per_year=365)
                self.assertEqual(report.trades.total_trades, 1)
                self.assertAlmostEqual(report.trades.asset_pnl["A"], -4)

    def test_zero_volume_expires_order_without_cost_or_trade(self) -> None:
        bars = [replace(b, volume=0) for b in load_ohlcv_csv(FIXTURES / "stop_gap.csv")]
        run = run_portfolio_backtest(
            {"A": bars},
            {"A": create_strategy("buy_and_hold")},
            execution=ExecutionConfig(fixed_commission=1),
        )
        self.assertEqual([o.status for o in run.orders], ["expired"])
        self.assertEqual(run.fills, [])
        report = analyze_portfolio(run, periods_per_year=365, benchmark="cash")
        self.assertEqual(report.final_equity, 1000)
        self.assertEqual(report.trades.total_transaction_costs, 0)
        self.assertEqual(report.annualized_volatility, 0)
        self.assertIsNone(report.sharpe)
        self.assertIsNone(report.information_ratio)
