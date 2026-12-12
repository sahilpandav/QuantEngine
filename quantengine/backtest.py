"""A minimal next-candle long/flat backtest for educational research."""

import math
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from quantengine.data import Candle


@dataclass(frozen=True)
class Trade:
    timestamp: datetime
    side: Literal["buy", "sell"]
    price: float
    units: float
    fee: float
    realized_pnl: float | None = None


@dataclass(frozen=True)
class PortfolioSnapshot:
    timestamp: datetime
    cash: float
    units: float
    equity: float


@dataclass(frozen=True)
class BacktestResult:
    equity: list[float]
    trades: list[Trade]
    cash: float
    units: float
    realized_pnl: float = 0.0
    unrealized_pnl: float = 0.0
    snapshots: list[PortfolioSnapshot] = field(default_factory=list)


@dataclass(frozen=True)
class TradeSummary:
    completed_trades: int
    wins: int
    losses: int
    breakeven: int
    win_rate: float | None
    total_fees: float
    candles_held: int
    exposure: float | None
    open_position: bool


def summarize_trades(result: BacktestResult) -> TradeSummary:
    """Summarize completed positions, paid fees, and close-to-close exposure.

    Win rate excludes breakeven trades. Exposure counts candle closes with an
    open position; it is None when the backtest has no candles.
    """
    completed = [trade for trade in result.trades if trade.side == "sell"]
    wins = sum(trade.realized_pnl > 0 for trade in completed)
    losses = sum(trade.realized_pnl < 0 for trade in completed)
    breakeven = len(completed) - wins - losses
    decided = wins + losses
    candles_held = sum(snapshot.units > 0 for snapshot in result.snapshots)
    return TradeSummary(
        completed_trades=len(completed), wins=wins, losses=losses,
        breakeven=breakeven, win_rate=wins / decided if decided else None,
        total_fees=sum(trade.fee for trade in result.trades),
        candles_held=candles_held,
        exposure=candles_held / len(result.snapshots) if result.snapshots else None,
        open_position=result.units > 0,
    )


def backtest_long_flat(
    candles: Iterable[Candle],
    signals: Iterable[int | None],
    *,
    initial_cash: float = 1000.0,
    fee_rate: float = 0.0,
) -> BacktestResult:
    """Execute each signal at the following candle's open.

    A 1 invests all available cash, a 0 sells all units, and None makes no
    change. Equity is marked at each candle's close. Open units are not sold
    at the end. Realized P/L includes both entry and exit fees. Unrealized
    P/L values an open position at the last close without a hypothetical exit
    fee. Fee rate applies to trade notional; slippage is not modeled.
    """
    if not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be finite and positive")
    if not math.isfinite(fee_rate) or not 0 <= fee_rate < 1:
        raise ValueError("fee_rate must be finite and in [0, 1)")

    observations = list(candles)
    decisions = list(signals)
    if len(observations) != len(decisions):
        raise ValueError("candles and signals must have the same length")
    if any(signal is not None and (type(signal) is not int or signal not in (0, 1))
           for signal in decisions):
        raise ValueError("signals must contain only None, 0, or 1")

    previous_time = None
    for candle in observations:
        timestamp = candle.timestamp
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("candle timestamps must include a timezone")
        if previous_time is not None and timestamp <= previous_time:
            raise ValueError("candle timestamps must be strictly increasing")
        if (not math.isfinite(candle.open) or candle.open <= 0
                or not math.isfinite(candle.close) or candle.close <= 0):
            raise ValueError("candle open and close prices must be finite and positive")
        previous_time = timestamp

    cash = float(initial_cash)
    units = 0.0
    entry_cost = 0.0
    realized_pnl = 0.0
    equity: list[float] = []
    trades: list[Trade] = []
    snapshots: list[PortfolioSnapshot] = []
    for index, candle in enumerate(observations):
        if index > 0:
            signal = decisions[index - 1]
            if signal == 1 and units == 0:
                entry_cost = cash
                units = cash / (candle.open * (1 + fee_rate))
                fee = units * candle.open * fee_rate
                cash = 0.0
                trades.append(Trade(candle.timestamp, "buy", candle.open, units, fee))
            elif signal == 0 and units > 0:
                fee = units * candle.open * fee_rate
                cash = units * candle.open - fee
                trade_pnl = cash - entry_cost
                realized_pnl += trade_pnl
                trades.append(Trade(candle.timestamp, "sell", candle.open, units, fee,
                                    trade_pnl))
                units = 0.0
                entry_cost = 0.0
        closing_equity = cash + units * candle.close
        equity.append(closing_equity)
        snapshots.append(PortfolioSnapshot(candle.timestamp, cash, units,
                                           closing_equity))

    unrealized_pnl = units * observations[-1].close - entry_cost if units else 0.0
    return BacktestResult(equity, trades, cash, units, realized_pnl,
                          unrealized_pnl, snapshots)
