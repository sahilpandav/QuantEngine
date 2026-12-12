import csv
import tempfile
import unittest
from pathlib import Path

from examples.run_backtest import write_results_csv
from quantengine import (backtest_long_flat, breakout_signal, load_ohlcv_csv,
                         moving_average_signal)


class ResultsExportTests(unittest.TestCase):
    def test_export_shows_close_signal_and_next_open_trade(self) -> None:
        sample = Path(__file__).resolve().parents[1] / "examples/sample_prices.csv"
        candles = load_ohlcv_csv(sample)
        signals = moving_average_signal([candle.close for candle in candles], 2, 3)
        result = backtest_long_flat(candles, signals)
        breakout_signals = breakout_signal(candles, 2)
        breakout_result = backtest_long_flat(candles, breakout_signals)
        benchmark = backtest_long_flat(candles, [1] * len(candles))

        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "results.csv"
            write_results_csv(output, candles, signals, result,
                              breakout_signals, breakout_result, benchmark)
            with output.open(encoding="utf-8", newline="") as source:
                rows = list(csv.DictReader(source))

        self.assertEqual(len(rows), len(candles))
        self.assertEqual(rows[3]["signal_at_close"], "1")
        self.assertEqual(rows[3]["trade_at_open"], "")
        self.assertEqual(rows[4]["trade_at_open"], "buy")
        self.assertEqual(rows[7]["trade_at_open"], "sell")
        self.assertEqual(float(rows[7]["realized_pnl"]), -500)
        self.assertEqual(float(rows[-1]["equity_at_close"]), result.equity[-1])
        self.assertEqual(float(rows[-1]["benchmark_equity_at_close"]),
                         benchmark.equity[-1])
        self.assertEqual(rows[0]["breakout_signal_at_close"], "")
        self.assertEqual(rows[4]["breakout_trade_at_open"], "buy")
        self.assertEqual(rows[7]["breakout_trade_at_open"], "sell")
        self.assertEqual(float(rows[-1]["breakout_equity_at_close"]),
                         breakout_result.equity[-1])


if __name__ == "__main__":
    unittest.main()
