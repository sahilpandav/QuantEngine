"""Indicators calculated from chronological price observations."""

import math
from collections.abc import Iterable

from quantengine.data import Candle


def simple_moving_average(prices: Iterable[float], window: int) -> list[float | None]:
    """Average each price and its preceding window - 1 prices.

    Results align with the input: positions without a full window are None.
    The current price is included, so a result at time t uses no later prices.
    """
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive integer")
    observations = list(prices)
    if any(not math.isfinite(price) or price <= 0 for price in observations):
        raise ValueError("Prices must be finite and greater than zero")

    result: list[float | None] = [None] * min(window - 1, len(observations))
    for index in range(window - 1, len(observations)):
        result.append(math.fsum(observations[index - window + 1:index + 1]) / window)
    return result


def moving_average_signal(
    prices: Iterable[float], short_window: int, long_window: int
) -> list[int | None]:
    """Return 1 when the short average exceeds the long average, else 0.

    Positions before the long average exists are None. Each signal uses the
    current and earlier prices; a backtest must execute it on a later candle.
    """
    if (
        isinstance(short_window, bool) or not isinstance(short_window, int)
        or isinstance(long_window, bool) or not isinstance(long_window, int)
        or short_window < 1 or short_window >= long_window
    ):
        raise ValueError("windows must be positive integers with short_window < long_window")

    observations = list(prices)
    short_average = simple_moving_average(observations, short_window)
    long_average = simple_moving_average(observations, long_window)
    return [
        None if slow is None else int(fast is not None and fast > slow)
        for fast, slow in zip(short_average, long_average)
    ]


def breakout_signal(candles: Iterable[Candle], lookback: int) -> list[int | None]:
    """Signal long above prior highs, flat below prior lows, otherwise hold.

    The current candle is excluded from the lookback. Signals are calculated
    at the close and must be executed at a later candle's open.
    """
    if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 1:
        raise ValueError("lookback must be a positive integer")
    observations = list(candles)
    for candle in observations:
        if (any(not math.isfinite(value) or value <= 0
                for value in (candle.high, candle.low, candle.close))
                or not candle.low <= candle.close <= candle.high):
            raise ValueError("candles must have finite, positive, consistent high, low, and close prices")

    signals: list[int | None] = []
    state: int | None = None
    for index, candle in enumerate(observations):
        if index >= lookback:
            previous = observations[index - lookback:index]
            if candle.close > max(item.high for item in previous):
                state = 1
            elif candle.close < min(item.low for item in previous):
                state = 0
        signals.append(state)
    return signals
