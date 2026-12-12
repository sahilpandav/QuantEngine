"""Fetch Binance Spot candles and run a moving-average backtest."""

import argparse
import csv
import json
from datetime import date, datetime, time, timezone
from pathlib import Path

from quantengine import (
    BacktestResult,
    BinanceHistoryProvider,
    BinanceRecentProvider,
    Candle,
    CsvProvider,
    MarketDataProvider,
    ParquetProvider,
    YahooDailyProvider,
    backtest_long_flat,
    breakout_signal,
    maximum_drawdown,
    moving_average_signal,
    summarize_trades,
    summarize_candles,
    save_parquet,
)


def write_results_csv(
    path: Path, candles: list[Candle], signals: list[int | None],
    result: BacktestResult, breakout_signals: list[int | None],
    breakout_result: BacktestResult, benchmark: BacktestResult,
) -> None:
    """Save each close's signals and portfolio state with next-open trades."""
    path.parent.mkdir(parents=True, exist_ok=True)
    trades_by_time = {trade.timestamp: trade for trade in result.trades}
    breakout_trades_by_time = {trade.timestamp: trade for trade in breakout_result.trades}
    with path.open("w", encoding="utf-8", newline="") as target:
        writer = csv.writer(target)
        writer.writerow((
            "timestamp", "open", "high", "low", "close", "volume",
            "signal_at_close", "trade_at_open", "trade_fee", "realized_pnl",
            "cash_at_close", "units_at_close", "equity_at_close",
            "breakout_signal_at_close", "breakout_trade_at_open",
            "breakout_trade_fee", "breakout_realized_pnl",
            "breakout_equity_at_close",
            "benchmark_equity_at_close",
        ))
        for candle, signal, snapshot, breakout_decision, breakout_equity, benchmark_equity in zip(
            candles, signals, result.snapshots, breakout_signals,
            breakout_result.equity, benchmark.equity,
        ):
            trade = trades_by_time.get(candle.timestamp)
            breakout_trade = breakout_trades_by_time.get(candle.timestamp)
            writer.writerow((
                candle.timestamp.isoformat(), candle.open, candle.high,
                candle.low, candle.close, candle.volume,
                "" if signal is None else signal,
                trade.side if trade else "",
                trade.fee if trade else "",
                trade.realized_pnl if trade and trade.realized_pnl is not None else "",
                snapshot.cash, snapshot.units, snapshot.equity,
                "" if breakout_decision is None else breakout_decision,
                breakout_trade.side if breakout_trade else "",
                breakout_trade.fee if breakout_trade else "",
                (breakout_trade.realized_pnl
                 if breakout_trade and breakout_trade.realized_pnl is not None else ""),
                breakout_equity,
                benchmark_equity,
            ))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_path", nargs="?", type=Path,
                        help="optional local OHLCV CSV or Parquet for an offline run")
    parser.add_argument("--yahoo-symbol", help="Yahoo daily equity/ETF symbol")
    parser.add_argument("--no-auto-adjust", action="store_true",
                        help="request Yahoo OHLC without automatic price adjustment")
    parser.add_argument("--symbol", default="BTCUSDT", help="Binance Spot pair")
    parser.add_argument("--interval", default="1d", help="Binance candle interval")
    parser.add_argument("--limit", type=int, default=200,
                        help="recent Binance candles (maximum 1000)")
    parser.add_argument("--start", help="historical range start date, YYYY-MM-DD (UTC)")
    parser.add_argument("--end", help="historical range end date, YYYY-MM-DD (UTC, excluded)")
    parser.add_argument("--cache-dir", type=Path, default=Path("data/cache"),
                        help="CSV snapshot directory for historical ranges")
    parser.add_argument("--refresh", action="store_true",
                        help="download the historical range again")
    parser.add_argument("--show-candles", action="store_true",
                        help="print every OHLCV candle used in the backtest")
    parser.add_argument("--output", type=Path,
                        help="save candle-by-candle signals, trades, and equity to CSV")
    parser.add_argument("--save-parquet", type=Path,
                        help="save the validated input candles as Parquet")
    parser.add_argument("--short", type=int, default=5, help="short average window")
    parser.add_argument("--long", type=int, default=20, help="long average window")
    parser.add_argument("--breakout-lookback", type=int, default=20,
                        help="prior candles used for breakout highs and lows")
    parser.add_argument("--initial-cash", type=float, default=1000.0)
    parser.add_argument("--fee-rate", type=float, default=0.0,
                        help="decimal fee on each trade, such as 0.001 for 0.1%%")
    args = parser.parse_args()

    if bool(args.start) != bool(args.end):
        parser.error("--start and --end must be supplied together")
    if args.csv_path and (args.start or args.refresh):
        parser.error("a CSV path cannot be combined with --start, --end, or --refresh")
    if args.csv_path and args.output and args.csv_path.resolve() == args.output.resolve():
        parser.error("--output must differ from the input CSV path")
    if args.refresh and not args.start:
        parser.error("--refresh requires --start and --end")
    if args.yahoo_symbol and (args.csv_path or not args.start):
        parser.error("--yahoo-symbol requires --start and --end and no local file")
    if args.no_auto_adjust and not args.yahoo_symbol:
        parser.error("--no-auto-adjust requires --yahoo-symbol")
    if args.csv_path and args.save_parquet and args.csv_path.resolve() == args.save_parquet.resolve():
        parser.error("--save-parquet must differ from the input file")

    try:
        provider: MarketDataProvider
        if args.csv_path:
            if args.csv_path.suffix.lower() == ".parquet":
                provider = ParquetProvider(args.csv_path)
                source = f"Local Parquet: {args.csv_path}"
            else:
                provider = CsvProvider(args.csv_path)
                source = f"Local CSV: {args.csv_path}"
        elif args.yahoo_symbol:
            provider = YahooDailyProvider(
                args.yahoo_symbol, date.fromisoformat(args.start),
                date.fromisoformat(args.end),
                auto_adjust=not args.no_auto_adjust,
                cache_dir=args.cache_dir, refresh=args.refresh,
            )
            source = f"Yahoo daily {args.yahoo_symbol}, {args.start} to {args.end} (Parquet cache)"
        elif args.start:
            start = datetime.combine(date.fromisoformat(args.start), time.min, timezone.utc)
            end = datetime.combine(date.fromisoformat(args.end), time.min, timezone.utc)
            provider = BinanceHistoryProvider(
                args.symbol, args.interval, start, end, args.cache_dir, args.refresh,
            )
            source = f"Binance Spot {args.symbol} {args.interval}, {args.start} to {args.end} UTC (CSV cache)"
        else:
            provider = BinanceRecentProvider(args.symbol, args.interval, args.limit)
            source = f"Binance Spot {args.symbol} {args.interval}, recent candles (live request)"
        candles = provider.load()
        if not candles:
            raise ValueError("data source returned no completed candles")
        provider_request = provider.describe_request()
        dataset_summary = summarize_candles(candles)
        if args.save_parquet:
            save_parquet(args.save_parquet, candles)
        closes = [candle.close for candle in candles]
        signals = moving_average_signal(closes, args.short, args.long)
        result = backtest_long_flat(
            candles, signals, initial_cash=args.initial_cash, fee_rate=args.fee_rate,
        )
        breakout_signals = breakout_signal(candles, args.breakout_lookback)
        breakout_result = backtest_long_flat(
            candles, breakout_signals,
            initial_cash=args.initial_cash, fee_rate=args.fee_rate,
        )
        # Both runs first act at the second candle's open and pay the same fee.
        buy_and_hold = backtest_long_flat(
            candles, [1] * len(candles),
            initial_cash=args.initial_cash, fee_rate=args.fee_rate,
        )
        if args.output:
            write_results_csv(args.output, candles, signals, result,
                              breakout_signals, breakout_result, buy_and_hold)
    except (OSError, ValueError) as error:
        parser.error(str(error))

    total_return = result.equity[-1] / args.initial_cash - 1.0
    drawdown = maximum_drawdown(result.equity)
    print(f"Data source: {source}")
    print(f"Provider request: {json.dumps(provider_request.to_dict(), sort_keys=True)}")
    print(f"Dataset SHA-256: {dataset_summary.content_sha256}")
    print(f"Period: {candles[0].timestamp.isoformat()} to {candles[-1].timestamp.isoformat()}")
    print(f"Strategy: SMA {args.short}/{args.long}; starting cash: {args.initial_cash:.2f}; fee rate: {args.fee_rate:.2%}")
    print(f"Candles: {len(candles)}")
    if args.show_candles:
        print("timestamp,open,high,low,close,volume")
        for candle in candles:
            print(f"{candle.timestamp.isoformat()},{candle.open},{candle.high},"
                  f"{candle.low},{candle.close},{candle.volume}")
    print(f"Signals: {signals.count(1)} long, {signals.count(0)} flat, "
          f"{signals.count(None)} waiting for averages")
    if not result.trades:
        print("Trades: none")
    for trade in result.trades:
        pnl = (f", realized P/L {trade.realized_pnl:+.2f}"
               if trade.realized_pnl is not None else "")
        print(f"{trade.timestamp.isoformat()} {trade.side}: "
              f"{trade.units:.6f} units at {trade.price:.2f} "
              f"(fee {trade.fee:.2f}{pnl})")
    print(f"Final equity: {result.equity[-1]:.2f}")
    print(f"Total profit/loss: {result.equity[-1] - args.initial_cash:+.2f}")
    print(f"  Realized from completed trades: {result.realized_pnl:+.2f}")
    print(f"  Unrealized on open position: {result.unrealized_pnl:+.2f}")
    print(f"Total return: {total_return:.2%}")
    print(f"Maximum drawdown: {max(0.0, drawdown):.2%}")
    print(f"Final cash: {result.cash:.2f}; units: {result.units:.6f}")
    summary = summarize_trades(result)
    win_rate = f"{summary.win_rate:.2%}" if summary.win_rate is not None else "n/a"
    exposure = f"{summary.exposure:.2%}" if summary.exposure is not None else "n/a"
    print("Trade performance:")
    print(f"  Completed trades: {summary.completed_trades}; wins: {summary.wins}; "
          f"losses: {summary.losses}; breakeven: {summary.breakeven}")
    print(f"  Win rate (excluding breakeven): {win_rate}")
    print(f"  Fees paid: {summary.total_fees:.2f}")
    print(f"  Held at close: {summary.candles_held}/{len(candles)} candles ({exposure}); "
          f"open position: {'yes' if summary.open_position else 'no'}")
    breakout_return = breakout_result.equity[-1] / args.initial_cash - 1.0
    breakout_summary = summarize_trades(breakout_result)
    print(f"Breakout comparison (prior {args.breakout_lookback} candle highs/lows):")
    print(f"  Final equity: {breakout_result.equity[-1]:.2f}")
    print(f"  Total return: {breakout_return:.2%}")
    print(f"  Maximum drawdown: {max(0.0, maximum_drawdown(breakout_result.equity)):.2%}")
    print(f"  Completed trades: {breakout_summary.completed_trades}; "
          f"fees paid: {breakout_summary.total_fees:.2f}")
    print(f"SMA minus breakout return: {total_return - breakout_return:+.2%}")
    benchmark_return = buy_and_hold.equity[-1] / args.initial_cash - 1.0
    print("Buy and hold benchmark (buy at second candle's open):")
    print(f"  Final equity: {buy_and_hold.equity[-1]:.2f}")
    print(f"  Total return: {benchmark_return:.2%}")
    print(f"  Maximum drawdown: {max(0.0, maximum_drawdown(buy_and_hold.equity)):.2%}")
    print(f"Strategy minus benchmark return: {total_return - benchmark_return:+.2%}")
    if args.output:
        print(f"Saved candle-by-candle results: {args.output}")


if __name__ == "__main__":
    main()
