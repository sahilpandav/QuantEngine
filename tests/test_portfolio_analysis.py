import unittest
from dataclasses import replace
from quantengine.indicators import exponential_moving_average, relative_strength_index
from quantengine.orders import ExecutionConfig, ExecutionSimulator, OrderManager
from quantengine.portfolio_analysis import diversification
from quantengine.portfolio_backtest import run_portfolio_backtest
from quantengine.risk import RiskConfig
from quantengine.strategies import create_strategy
from tests.test_phase7_strategies import candles


class AnalysisTests(unittest.TestCase):
    def test_concentration_and_alignment(self):
        a = candles([10, 10, 11, 12, 12])
        b = candles([10, 10, 12, 8, 8])
        data = {"A": a, "B": b}
        run = run_portfolio_backtest(
            data,
            {s: create_strategy("buy_and_hold") for s in data},
            initial_cash=100,
            risk=RiskConfig(sizing="fixed", fixed_units=1),
        )
        first, last = run.snapshots[0], run.snapshots[-1]
        self.assertEqual(first.units, {})
        self.assertEqual(last.units, {"A": 1, "B": 1})
        self.assertIsNone(diversification(data, first).concentration)
        result = diversification(
            data | {"C": a[:2] + a[3:], "D": candles([2] * 5)}, last
        )
        self.assertAlmostEqual(result.cash_weight, 0.8)
        self.assertAlmostEqual(result.concentration, 0.52)
        self.assertAlmostEqual(result.correlations["A"]["A"], 1)
        self.assertEqual(result.observations["A"]["C"], 2)
        self.assertIsNone(result.correlations["A"]["C"])
        self.assertIsNone(result.correlations["A"]["D"])

    def test_square_root_impact_uses_only_prior_volume(self):
        a = [replace(bar, volume=v) for bar, v in zip(candles([100] * 3), [100, 0, 50])]
        ex = ExecutionConfig(impact_rate=0.02)
        run = run_portfolio_backtest(
            {"A": a},
            {"A": create_strategy("buy_and_hold")},
            initial_cash=5000,
            risk=RiskConfig(sizing="fixed", fixed_units=25),
            execution=ex,
        )
        self.assertAlmostEqual(run.fills[0].price, 101)
        self.assertAlmostEqual(run.snapshots[1].equity, 4975)
        self.assertAlmostEqual(ex.buy_price(100), 102)
        manager = OrderManager()
        order = manager.create("A", "sell", 25)
        manager.submit(order.id, 0)
        sale = ExecutionSimulator(ex).process(
            manager, order.id, a[0], 1, cash=0, held_units=25
        )
        self.assertAlmostEqual(sale.price, 99)
        with self.assertRaises(ValueError):
            ExecutionConfig(impact_rate=1)

    def test_online_signals_match_indicators_after_reset(self):
        prices = [10, 9, 8, 7, 6, 10, 13, 8, 7, 15]
        ema = exponential_moving_average(prices, 3)
        rsi = relative_strength_index(prices, 3)
        for name, expected in [
            (
                "ema_trend",
                [None if e is None else int(p > e) for p, e in zip(prices, ema)],
            ),
            (
                "rsi_reversion",
                [None if x is None or 30 < x < 50 else int(x <= 30) for x in rsi],
            ),
        ]:
            strategy = create_strategy(name, window=3)
            for _ in range(2):
                self.assertEqual(
                    [strategy.on_close(b) for b in candles(prices)], expected
                )
                strategy.reset()
        with self.assertRaises(ValueError):
            create_strategy("rsi_reversion", lower=55)
