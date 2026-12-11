"""A minimal next-candle long/flat backtest for educational research."""

import math
from collections.abc import Iterable
from dataclasses import dataclass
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


@dataclass(frozen=True)
class BacktestResult:
    equity: list[float]
    trades: list[Trade]
    cash: float
    units: float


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
    at the end. Fee rate applies to trade notional; slippage is not modeled.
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
    equity: list[float] = []
    trades: list[Trade] = []
    for index, candle in enumerate(observations):
        if index > 0:
            signal = decisions[index - 1]
            if signal == 1 and units == 0:
                units = cash / (candle.open * (1 + fee_rate))
                fee = units * candle.open * fee_rate
                cash = 0.0
                trades.append(Trade(candle.timestamp, "buy", candle.open, units, fee))
            elif signal == 0 and units > 0:
                fee = units * candle.open * fee_rate
                cash = units * candle.open - fee
                trades.append(Trade(candle.timestamp, "sell", candle.open, units, fee))
                units = 0.0
        equity.append(cash + units * candle.close)

    return BacktestResult(equity, trades, cash, units)
