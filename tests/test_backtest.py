import math
import unittest
from datetime import datetime, timedelta, timezone

from quantengine import Candle, backtest_long_flat, summarize_trades


def make_candles(opens: list[float], closes: list[float]) -> list[Candle]:
    start = datetime(2025, 1, 1, tzinfo=timezone.utc)
    return [
        Candle(start + timedelta(days=index), opened, max(opened, closed),
               min(opened, closed), closed, 10)
        for index, (opened, closed) in enumerate(zip(opens, closes))
    ]


class BacktestTests(unittest.TestCase):
    def test_uses_previous_signal_at_next_open(self) -> None:
        candles = make_candles([100, 120, 140, 160], [110, 130, 150, 170])
        result = backtest_long_flat(candles, [1, 1, 0, 1], initial_cash=1000)

        for actual, expected in zip(result.equity, [1000, 1000 * 130 / 120,
                                                    1000 * 150 / 120, 1000 * 160 / 120]):
            self.assertAlmostEqual(actual, expected)
        self.assertEqual([trade.side for trade in result.trades], ["buy", "sell"])
        self.assertEqual([trade.timestamp for trade in result.trades],
                         [candles[1].timestamp, candles[3].timestamp])
        self.assertEqual(result.units, 0)
        self.assertAlmostEqual(result.cash, 1000 * 160 / 120)
        self.assertEqual(len(result.snapshots), len(candles))
        self.assertEqual(result.snapshots[0].cash, 1000)
        self.assertEqual(result.snapshots[0].units, 0)
        self.assertAlmostEqual(result.snapshots[1].units, 1000 / 120)
        self.assertEqual([snapshot.equity for snapshot in result.snapshots], result.equity)

    def test_fees_and_open_position_at_end(self) -> None:
        candles = make_candles([100, 100, 100], [100, 100, 100])
        result = backtest_long_flat(candles, [1, 0, 1],
                                    initial_cash=1000, fee_rate=0.01)

        self.assertAlmostEqual(result.equity[0], 1000)
        self.assertAlmostEqual(result.equity[1], 1000 / 1.01)
        self.assertAlmostEqual(result.equity[2], 1000 / 1.01 * 0.99)
        self.assertEqual(len(result.trades), 2)
        self.assertGreater(result.trades[0].fee, 0)
        self.assertGreater(result.trades[1].fee, 0)
        self.assertIsNone(result.trades[0].realized_pnl)
        self.assertAlmostEqual(result.trades[1].realized_pnl, result.cash - 1000)
        self.assertAlmostEqual(result.realized_pnl, result.cash - 1000)
        self.assertEqual(result.unrealized_pnl, 0)
        self.assertEqual(result.units, 0)

        holding = backtest_long_flat(candles[:2], [1, 0], fee_rate=0.01)
        self.assertEqual(len(holding.trades), 1)
        self.assertGreater(holding.units, 0)
        self.assertEqual(holding.cash, 0)
        self.assertEqual(holding.realized_pnl, 0)
        self.assertAlmostEqual(holding.unrealized_pnl, holding.equity[-1] - 1000)

    def test_realized_and_open_profit_reconcile_with_final_equity(self) -> None:
        candles = make_candles([100, 100, 120, 80], [100, 100, 120, 90])
        result = backtest_long_flat(candles, [1, 0, 1, None],
                                    initial_cash=1000, fee_rate=0.01)

        self.assertEqual([trade.side for trade in result.trades], ["buy", "sell", "buy"])
        self.assertGreater(result.realized_pnl, 0)
        self.assertGreater(result.unrealized_pnl, 0)
        self.assertAlmostEqual(result.trades[1].realized_pnl, result.realized_pnl)
        self.assertAlmostEqual(result.realized_pnl + result.unrealized_pnl,
                               result.equity[-1] - 1000)

    def test_rejects_invalid_inputs(self) -> None:
        candles = make_candles([100, 110], [105, 115])
        for kwargs in ({"initial_cash": 0}, {"initial_cash": math.inf},
                       {"fee_rate": -0.01}, {"fee_rate": 1}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                backtest_long_flat(candles, [None, 1], **kwargs)
        for signals in ([1], [True, 0], [2, 0]):
            with self.subTest(signals=signals), self.assertRaises(ValueError):
                backtest_long_flat(candles, signals)
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            backtest_long_flat(list(reversed(candles)), [None, 1])
        with self.assertRaisesRegex(ValueError, "finite and positive"):
            backtest_long_flat(make_candles([0], [105]), [None])

    def test_empty_input_returns_starting_cash(self) -> None:
        result = backtest_long_flat([], [], initial_cash=500)
        self.assertEqual(result.equity, [])
        self.assertEqual(result.trades, [])
        self.assertEqual(result.cash, 500)
        self.assertEqual(result.units, 0)
        self.assertEqual(result.snapshots, [])

    def test_trade_summary_counts_outcomes_fees_and_exposure(self) -> None:
        prices = [100, 100, 120, 100, 90, 100, 100, 100, 100]
        candles = make_candles(prices, prices)
        result = backtest_long_flat(candles, [1, 0, 1, 0, 1, 0, 1, 1, None])
        summary = summarize_trades(result)

        self.assertEqual(summary.completed_trades, 3)
        self.assertEqual((summary.wins, summary.losses, summary.breakeven), (1, 1, 1))
        self.assertEqual(summary.win_rate, 0.5)
        self.assertAlmostEqual(summary.total_fees,
                               sum(trade.fee for trade in result.trades))
        self.assertEqual(summary.candles_held, 5)
        self.assertAlmostEqual(summary.exposure, 5 / 9)
        self.assertTrue(summary.open_position)

    def test_trade_summary_handles_no_completed_trades(self) -> None:
        empty = summarize_trades(backtest_long_flat([], []))
        self.assertEqual(empty.completed_trades, 0)
        self.assertIsNone(empty.win_rate)
        self.assertIsNone(empty.exposure)

        holding = summarize_trades(backtest_long_flat(
            make_candles([100, 100], [100, 100]), [1, None], fee_rate=0.01,
        ))
        self.assertEqual(holding.completed_trades, 0)
        self.assertEqual(holding.candles_held, 1)
        self.assertEqual(holding.exposure, 0.5)
        self.assertGreater(holding.total_fees, 0)
        self.assertTrue(holding.open_position)
