import math
import unittest
from datetime import datetime, timedelta, timezone

from quantengine import (BuyAndHold, Candle, ExecutionConfig, RiskConfig,
                         StrategyHandler, run_portfolio_backtest)


class AlwaysLong(StrategyHandler):
    def on_close(self, candle):
        return 1


class FromSecondClose(StrategyHandler):
    def on_close(self, candle):
        return int(candle.timestamp.hour != 22)


def bars(*prices):
    start = datetime(2025, 1, 1, 22, tzinfo=timezone.utc)
    for i, item in enumerate(prices):
        opened, closed, volume = item if isinstance(item, tuple) else (item, item, 1000)
        yield Candle(start + timedelta(hours=i), opened, max(opened, closed),
                     min(opened, closed), closed, volume)


def simulate(config, *prices, **kwargs):
    return run_portfolio_backtest({"A": bars(*prices)}, {"A": AlwaysLong()},
                                  initial_cash=10_000, risk=config, **kwargs)


class RiskTests(unittest.TestCase):
    def test_sizing_methods_and_capital_budget(self):
        for config, expected in [
            (RiskConfig(sizing="fixed", fixed_units=8), 8),
            (RiskConfig(max_position_fraction=0.25), 50),
            (RiskConfig(sizing="risk", risk_per_trade=0.01, stop_loss=0.05), 40),
        ]:
            with self.subTest(config=config):
                run = simulate(config, 50, 50)
                self.assertAlmostEqual(run.fills[0].quantity, expected)
        run = simulate(RiskConfig(), 50, 50, allocation_fraction=0.1)
        self.assertEqual(run.fills[0].quantity, 20)

    def test_volatility_uses_only_completed_returns(self):
        rule = RiskConfig(sizing="volatility", volatility_target=0.01, volatility_window=2)
        run = simulate(rule, 100, 100, 100, 110, 110)
        self.assertEqual(run.fills[0].timestamp.hour, 2)
        sigma = math.sqrt(0.005)  # sample dispersion of 0% and 10%
        self.assertAlmostEqual(run.fills[0].quantity, 100 / (110 * sigma))

    def test_gap_and_competing_orders_cannot_bypass_limits(self):
        gap = simulate(RiskConfig(max_position_fraction=0.3), 100, 120)
        self.assertFalse(gap.fills)
        self.assertEqual(gap.orders[0].rejection_reason, "entry_limit_at_open")
        for rule in (RiskConfig(max_positions=1), RiskConfig(max_exposure=0.75)):
            result = run_portfolio_backtest(
                {s: bars(10, 10) for s in "BA"}, {s: BuyAndHold() for s in "AB"}, risk=rule,
            )
            self.assertEqual([f.symbol for f in result.fills], ["A"])
            self.assertEqual(result.orders[1].status, "rejected")

    def test_cap_includes_friction(self):
        result = simulate(RiskConfig(max_exposure=0.5), 100, 100,
                          execution=ExecutionConfig(fixed_commission=10, fixed_slippage=2))
        self.assertAlmostEqual(result.fills[0].quantity, 4995 / 101)
        self.assertAlmostEqual(result.snapshots[-1].exposure, 0.5)

    def test_protection_survives_partial_sale_and_reversal(self):
        for rule, close, reason in [(RiskConfig(stop_loss=0.1), 90, "stop_loss"),
                                    (RiskConfig(take_profit=0.1), 110, "take_profit")]:
            run = simulate(rule, 100, (100, close, 20), 80, 105)
            self.assertEqual(run.risk_decisions[0].reason, reason)
            self.assertEqual([(f.side, f.quantity, f.price) for f in run.fills],
                             [("buy", 100, 100), ("sell", 20, 80), ("sell", 80, 105)])
            self.assertEqual(run.portfolio.cash, 10_000)

    def test_costs_can_halt_another_buy_at_the_same_open(self):
        run = run_portfolio_backtest(
            {s: bars(100, 100) for s in "AB"}, {s: BuyAndHold() for s in "AB"},
            risk=RiskConfig(daily_loss_limit=0.01),
            execution=ExecutionConfig(fixed_commission=10),
        )
        self.assertEqual([f.symbol for f in run.fills], ["A"])
        self.assertEqual(run.orders[1].rejection_reason, "daily_loss_limit")

    def test_daily_freeze_resets_but_drawdown_survives_midnight(self):
        for rule, count in [(RiskConfig(daily_loss_limit=0.05), 2),
                            (RiskConfig(max_drawdown=0.05), 1)]:
            run = run_portfolio_backtest(
                {"A": bars(100, (100, 80, 100), 80, 80), "B": bars(10, 10, 10, 10)},
                {"A": BuyAndHold(), "B": FromSecondClose()}, initial_cash=1000,
                risk=rule, allocation_fraction=0.5, execution=ExecutionConfig(max_participation=0.1)
            )
            self.assertEqual(len(run.fills), count)

    def test_invalid_settings_and_shared_strategy(self):
        for options in (dict(sizing="risk", risk_per_trade=0.01), dict(max_positions=True),
                        dict(max_exposure=1.1), dict(stop_loss=float("nan")),
                        dict(volatility_window=1), dict(sizing="fixed", fixed_units=-1)):
            with self.assertRaises(ValueError):
                RiskConfig(**options)
        strategy = AlwaysLong()
        with self.assertRaisesRegex(ValueError, "separate"):
            run_portfolio_backtest({"A": [], "B": []}, {"A": strategy, "B": strategy})
