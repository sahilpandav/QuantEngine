"""Single-asset, next-open long/flat backtest using aligned arrays."""

import math
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

from quantengine.data import Candle


@dataclass(frozen=True)
class VectorizedBacktestResult:
    """Input-aligned close positions, returns, costs, and equity curves."""

    positions: list[int]
    turnover: list[int]
    gross_returns: list[float]
    net_returns: list[float]
    fee_factors: list[float]
    gross_equity: list[float]
    equity: list[float]


def backtest_long_flat_vectorized(
    candles: Iterable[Candle],
    signals: Iterable[int | None],
    *,
    initial_cash: float = 1000.0,
    fee_rate: float = 0.0,
) -> VectorizedBacktestResult:
    """Invest all cash at the next open; mark equity at each close.

    A close signal of 1 requests long, 0 requests flat, and None holds the
    previous target. First-bar signals cannot execute until the second open.
    Buying incurs a factor of 1/(1+fee_rate); selling incurs 1-fee_rate.
    Fractional units, no slippage, and no forced final liquidation are assumed.
    """
    if not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be finite and positive")
    if not math.isfinite(fee_rate) or not 0 <= fee_rate < 1:
        raise ValueError("fee_rate must be finite and in [0, 1)")

    observations = list(candles)
    decisions = list(signals)
    if len(observations) != len(decisions):
        raise ValueError("candles and signals must have the same length")
    if any(value is not None and (type(value) is not int or value not in (0, 1))
           for value in decisions):
        raise ValueError("signals must contain only None, 0, or 1")

    previous_time = None
    for candle in observations:
        stamp = candle.timestamp
        if stamp.tzinfo is None or stamp.utcoffset() is None:
            raise ValueError("candle timestamps must include a timezone")
        if previous_time is not None and stamp <= previous_time:
            raise ValueError("candle timestamps must be strictly increasing")
        if (not math.isfinite(candle.open) or candle.open <= 0
                or not math.isfinite(candle.close) or candle.close <= 0):
            raise ValueError("candle open and close prices must be finite and positive")
        previous_time = stamp

    if not observations:
        return VectorizedBacktestResult([], [], [], [], [], [], [])

    opens = np.fromiter((item.open for item in observations), dtype=np.float64)
    closes = np.fromiter((item.close for item in observations), dtype=np.float64)

    # Signal t is known only after close t. Forward filling None means hold.
    positions = (pd.Series(decisions, dtype="float64")
                 .shift(1).ffill().fillna(0).to_numpy(dtype=np.int8))
    previous_positions = np.r_[0, positions[:-1]]
    changes = positions - previous_positions

    # Separate the prior-close-to-open gap from the current open-to-close move.
    overnight = np.ones(len(opens))
    overnight[1:] = np.where(previous_positions[1:] == 1,
                             opens[1:] / closes[:-1], 1.0)
    intraday = np.where(positions == 1, closes / opens, 1.0)
    intraday[0] = 1.0  # The initial portfolio starts flat at the first close.
    gross_factors = overnight * intraday
    fee_factors = np.where(changes == 1, 1 / (1 + fee_rate),
                           np.where(changes == -1, 1 - fee_rate, 1.0))
    net_factors = gross_factors * fee_factors
    gross_equity = initial_cash * np.cumprod(gross_factors)
    equity = initial_cash * np.cumprod(net_factors)

    return VectorizedBacktestResult(
        positions.tolist(), np.abs(changes).tolist(),
        (gross_factors - 1).tolist(), (net_factors - 1).tolist(),
        fee_factors.tolist(), gross_equity.tolist(), equity.tolist(),
    )
