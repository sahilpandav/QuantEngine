"""Run the moving-average research pipeline on a local OHLCV CSV file."""

import argparse
from pathlib import Path

from quantengine import (
    backtest_long_flat,
    load_ohlcv_csv,
    maximum_drawdown,
    moving_average_signal,
)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", type=Path, help="OHLCV CSV file to analyze")
    parser.add_argument("--short", type=int, default=2, help="short average window")
    parser.add_argument("--long", type=int, default=3, help="long average window")
    parser.add_argument("--initial-cash", type=float, default=1000.0)
    parser.add_argument("--fee-rate", type=float, default=0.0,
                        help="decimal fee on each trade, such as 0.001 for 0.1%%")
    args = parser.parse_args()

    try:
        candles = load_ohlcv_csv(args.csv_path)
        if not candles:
            raise ValueError("CSV must contain at least one candle")
        closes = [candle.close for candle in candles]
        signals = moving_average_signal(closes, args.short, args.long)
        result = backtest_long_flat(
            candles, signals, initial_cash=args.initial_cash, fee_rate=args.fee_rate,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))

    total_return = result.equity[-1] / args.initial_cash - 1.0
    drawdown = maximum_drawdown(result.equity)
    print(f"Candles: {len(candles)}")
    for trade in result.trades:
        print(f"{trade.timestamp.isoformat()} {trade.side}: "
              f"{trade.units:.6f} units at {trade.price:.2f} "
              f"(fee {trade.fee:.2f})")
    print(f"Final equity: {result.equity[-1]:.2f}")
    print(f"Total return: {total_return:.2%}")
    print(f"Maximum drawdown: {drawdown:.2%}")
    print(f"Final cash: {result.cash:.2f}; units: {result.units:.6f}")


if __name__ == "__main__":
    main()
