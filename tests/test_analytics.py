import json
import math
import unittest
from datetime import datetime, timedelta, timezone
from statistics import linear_regression, stdev

import numpy as np

from quantengine import (Benchmark, BuyAndHold, Candle, ExecutionConfig, RiskConfig,
                         StrategyHandler, analyze_portfolio, buy_and_hold_benchmark,
                         run_portfolio_backtest)


START = datetime(2024, 12, 30, tzinfo=timezone.utc)


def history(prices, step=timedelta(days=1)):
    for i, price in enumerate(prices):
        opened = prices[0] if i == 1 else price
        yield Candle(START + i * step, opened, max(opened, price), min(opened, price),
                     price, 1000)


def hold(prices, step=timedelta(days=1)):
    return run_portfolio_backtest({"A": history(prices, step)}, {"A": BuyAndHold()})


class Sequence(StrategyHandler):
    def __init__(self, signals):
        self.signals = signals

    def reset(self):
        self.it = iter(self.signals)

    def on_close(self, candle):
        return next(self.it)


class AnalyticsTests(unittest.TestCase):
    def test_compounding_drawdown_and_calendar_boundaries(self):
        run = hold([100, 110, 99])
        report = analyze_portfolio(run, periods_per_year=365, confidence=0.75)
        self.assertAlmostEqual(report.total_return, -0.01)
        self.assertAlmostEqual(report.annualized_return, 0)
        self.assertAlmostEqual(report.cagr, 0.99 ** (365.25 / 2) - 1)
        self.assertAlmostEqual(report.max_drawdown, 0.1)
        self.assertAlmostEqual(report.average_drawdown, 0.1 / 3)
        self.assertAlmostEqual(report.calmar, report.cagr / 0.1)
        self.assertEqual(report.longest_drawdown_periods, 1)
        self.assertIsNone(report.recovery_periods)
        self.assertAlmostEqual(report.daily_returns["2024-12-31"], 0.1)
        self.assertAlmostEqual(report.monthly_returns["2025-01"], -0.1)
        self.assertAlmostEqual(report.yearly_returns["2024"], 0.1)
        self.assertAlmostEqual(report.yearly_returns["2025"], -0.1)
        self.assertAlmostEqual(list(report.cumulative_returns.values())[-1], -0.01)
        self.assertAlmostEqual(report.historical_var, 0.1)
        self.assertAlmostEqual(report.expected_shortfall, 0.1)
        self.assertEqual(report.final_equity, 990)
        self.assertEqual(report.net_profit, -10)
        self.assertEqual(report.trades.asset_pnl, {"A": -10})
        self.assertEqual(report.trades.total_trades, 0)
        self.assertAlmostEqual(report.average_exposure, 2 / 3)
        self.assertEqual(report.cash_utilization, 1)
        self.assertEqual(report.current_exposure, 1)

    def test_tail_fraction_recovery_and_reference_statistics(self):
        run = hold([100, 80, 72, 90, 108], timedelta(hours=6))
        report = analyze_portfolio(run, periods_per_year=1461, confidence=0.625)
        self.assertEqual(report.longest_drawdown_periods, 3)
        self.assertEqual(report.recovery_periods, 2)
        self.assertAlmostEqual(report.max_drawdown, 0.28)
        self.assertAlmostEqual(report.daily_returns["2024-12-30"], -0.1)
        self.assertAlmostEqual(report.daily_returns["2024-12-31"], 0.2)
        self.assertAlmostEqual(report.total_return, 0.08)
        self.assertAlmostEqual(report.historical_var, 0.1)
        self.assertAlmostEqual(report.expected_shortfall, (0.2 + 0.5 * 0.1) / 1.5)
        r = np.array([-0.2, -0.1, 0.25, 0.2])
        self.assertAlmostEqual(report.annualized_volatility, np.std(r, ddof=1) * math.sqrt(1461))
        self.assertAlmostEqual(report.downside_deviation, math.sqrt(0.05 * 1461 / 4))
        self.assertAlmostEqual(report.sharpe, np.mean(r) * 1461 / report.annualized_volatility)
        self.assertAlmostEqual(report.sortino, np.mean(r) * 1461 / report.downside_deviation)

    def test_benchmark_alignment_regression_and_risk_free_conversion(self):
        run = hold([100, 110, 99, 99], timedelta(days=90))
        dates = [s.timestamp for s in run.snapshots]
        b = [0.05, -0.05, 0]
        benchmark = Benchmark("index", dates[0], dict(zip(dates[1:], b)))
        report = analyze_portfolio(run, periods_per_year=4, benchmark=benchmark,
                                   annual_risk_free_rate=1.01 ** 4 - 1)
        fit = linear_regression([x - 0.01 for x in b], [0.09, -0.11, -0.01])
        self.assertAlmostEqual(report.beta, fit.slope)
        self.assertAlmostEqual(report.alpha, fit.intercept * 4)
        self.assertAlmostEqual(report.tracking_error, stdev(b) * 2)
        self.assertAlmostEqual(report.information_ratio, 0)
        self.assertAlmostEqual(report.benchmark_total_return, -0.0025)
        self.assertAlmostEqual(report.sharpe, -0.04 / 0.2)
        self.assertAlmostEqual(list(report.excess_returns.values())[0], 0.05)
        for bad in (Benchmark("wrong start", dates[0] - timedelta(days=1), benchmark.returns),
                    Benchmark("gap", dates[0], dict(zip(dates[1:], b[:2]))),
                    Benchmark("invalid", dates[0], dict.fromkeys(dates[1:], math.nan))):
            with self.assertRaises(ValueError):
                analyze_portfolio(run, periods_per_year=4, benchmark=bad)

    def test_comparison_uses_identical_costs_and_actual_entry(self):
        candles = list(history([100, 100, 105]))
        run = run_portfolio_backtest({"A": candles}, {"A": BuyAndHold()},
                                      execution=ExecutionConfig(commission_rate=0.01))
        reference = buy_and_hold_benchmark(run, "ETF", candles)
        report = analyze_portfolio(run, periods_per_year=365, benchmark=reference)
        self.assertAlmostEqual(report.benchmark_total_return, 1.05 / 1.01 - 1)
        self.assertEqual(report.tracking_error, 0)
        self.assertIsNone(report.information_ratio)
        self.assertAlmostEqual(report.beta, 1)
        with self.assertRaisesRegex(ValueError, "fully execute"):
            buy_and_hold_benchmark(run, "ETF", candles[:1])

    def test_partial_exits_and_open_assets(self):
        # One unit sold at 110 and one at 90. The two fills close one flat trade.
        prices = [100, 100, 110, 90]
        candles = list(history(prices))
        second = candles[1]
        candles[1] = Candle(second.timestamp, 100, 100, 100, 100, 1)
        run = run_portfolio_backtest(
            {"A": candles, "B": history([50, 50, 55])},
            {"A": Sequence([1, 0, None, None]), "B": BuyAndHold()},
            risk=RiskConfig(sizing="fixed", fixed_units=2),
        )
        report = analyze_portfolio(run, periods_per_year=365)
        self.assertEqual(report.stale_observations, 1)
        self.assertEqual(report.trades.total_trades, 1)
        self.assertEqual(report.trades.breakeven, 1)
        self.assertEqual(report.trades.average_holding_days, 2)
        self.assertEqual(report.trades.asset_pnl, {"A": 0, "B": 10})
        self.assertIsNone(report.trades.profit_factor)

    def test_wins_losses_costs_and_turnover(self):
        run = run_portfolio_backtest(
            {"A": history([100, 100, 120, 100, 110, 100, 90])},
            {"A": Sequence([1, 0, 1, 0, 1, 0, None])},
            risk=RiskConfig(sizing="fixed", fixed_units=1),
            execution=ExecutionConfig(fixed_commission=1, fixed_slippage=1),
        )
        t = analyze_portfolio(run, periods_per_year=365).trades
        # Each round trip costs four. Net results are +16, +6 and -14.
        self.assertEqual((t.total_trades, t.wins, t.losses, t.breakeven), (3, 2, 1, 0))
        self.assertEqual((t.average_win, t.average_loss, t.largest_win, t.largest_loss),
                         (11, -14, 16, -14))
        self.assertEqual((t.gross_profit, t.gross_loss, t.expectancy), (22, -14, 8 / 3))
        self.assertEqual((t.win_rate, t.loss_rate, t.profit_factor), (2 / 3, 1 / 3, 22 / 14))
        self.assertEqual((t.max_consecutive_wins, t.max_consecutive_losses), (2, 1))
        self.assertEqual((t.commissions, t.execution_drag, t.total_transaction_costs), (6, 6, 12))
        self.assertAlmostEqual(t.turnover, 620 / np.mean([1000, 998, 1016, 1014, 1022, 1020, 1008]))

    def test_undefined_metrics_and_invalid_settings(self):
        run = hold([100, 100, 100])
        report = analyze_portfolio(run, periods_per_year=365, benchmark="cash")
        for value in (report.sharpe, report.sortino, report.calmar, report.alpha,
                      report.beta, report.information_ratio, report.trades.expectancy,
                      report.trades.win_rate, report.trades.profit_factor):
            self.assertIsNone(value)
        single = analyze_portfolio(hold([100]), periods_per_year=365)
        self.assertIsNone(json.loads(single.to_json())["annualized_volatility"])
        self.assertIsNone(single.cagr)
        rf = analyze_portfolio(run, periods_per_year=2, annual_risk_free_rate=0.21,
                               benchmark="risk_free")
        self.assertAlmostEqual(rf.benchmark_total_return, 0.21)
        with self.assertRaises(ValueError):
            analyze_portfolio(hold([]), periods_per_year=365)
        for settings in ({"periods_per_year": 0}, {"confidence": 1},
                         {"annual_risk_free_rate": -1}, {"confidence": math.nan}):
            with self.assertRaises(ValueError):
                analyze_portfolio(run, **({"periods_per_year": 365} | settings))
