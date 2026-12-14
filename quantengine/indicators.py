"""Indicators calculated from chronological price observations."""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from quantengine.data import Candle
from quantengine.returns import arithmetic_returns
from quantengine.time_series import rolling_standard_deviation, rolling_z_scores


@dataclass(frozen=True)
class BollingerBands:
    middle: list[float | None]
    upper: list[float | None]
    lower: list[float | None]


@dataclass(frozen=True)
class MACD:
    line: list[float | None]
    signal: list[float | None]
    histogram: list[float | None]


@dataclass(frozen=True)
class DonchianChannels:
    upper: list[float | None]
    lower: list[float | None]


def _positive_prices(prices: Iterable[float]) -> list[float]:
    observations = list(prices)
    if any(not math.isfinite(price) or price <= 0 for price in observations):
        raise ValueError("Prices must be finite and greater than zero")
    return observations


def _window(window: int) -> None:
    if isinstance(window, bool) or not isinstance(window, int) or window < 1:
        raise ValueError("window must be a positive integer")


def _candles(candles: Iterable[Candle]) -> list[Candle]:
    observations = list(candles)
    for candle in observations:
        if (any(not math.isfinite(value) or value <= 0
                for value in (candle.high, candle.low, candle.close))
                or not candle.low <= candle.close <= candle.high):
            raise ValueError("candles must have finite, positive, consistent high, low, and close prices")
    return observations


def simple_moving_average(prices: Iterable[float], window: int) -> list[float | None]:
    """Average each price and its preceding window - 1 prices.

    Results align with the input: positions without a full window are None.
    The current price is included, so a result at time t uses no later prices.
    """
    _window(window)
    observations = _positive_prices(prices)

    result: list[float | None] = [None] * min(window - 1, len(observations))
    for index in range(window - 1, len(observations)):
        result.append(math.fsum(observations[index - window + 1:index + 1]) / window)
    return result


def exponential_moving_average(prices: Iterable[float], window: int) -> list[float | None]:
    """SMA-seeded EMA with alpha=2/(window+1); None before the seed."""
    _window(window)
    observations = _positive_prices(prices)
    result: list[float | None] = [None] * min(window - 1, len(observations))
    if len(observations) < window:
        return result
    previous = math.fsum(observations[:window]) / window
    result.append(previous)
    alpha = 2 / (window + 1)
    for price in observations[window:]:
        previous += alpha * (price - previous)
        result.append(previous)
    return result


def relative_strength_index(prices: Iterable[float], window: int = 14) -> list[float | None]:
    """Wilder RSI, seeded from the first window price changes."""
    _window(window)
    observations = _positive_prices(prices)
    result: list[float | None] = [None] * min(window, len(observations))
    if len(observations) <= window:
        return result
    changes = [current - previous for previous, current in zip(observations, observations[1:])]
    gain = math.fsum(max(change, 0) for change in changes[:window]) / window
    loss = math.fsum(max(-change, 0) for change in changes[:window]) / window

    def score(avg_gain: float, avg_loss: float) -> float:
        if avg_loss == 0:
            return 100.0 if avg_gain > 0 else 50.0
        return 100 - 100 / (1 + avg_gain / avg_loss)

    result.append(score(gain, loss))
    for change in changes[window:]:
        gain = (gain * (window - 1) + max(change, 0)) / window
        loss = (loss * (window - 1) + max(-change, 0)) / window
        result.append(score(gain, loss))
    return result


def average_true_range(candles: Iterable[Candle], window: int = 14) -> list[float | None]:
    """Wilder ATR; first true range is first high-low, then uses prior close."""
    _window(window)
    observations = _candles(candles)
    ranges = [max(candle.high - candle.low,
                  abs(candle.high - observations[i - 1].close) if i else 0,
                  abs(candle.low - observations[i - 1].close) if i else 0)
              for i, candle in enumerate(observations)]
    result: list[float | None] = [None] * min(window - 1, len(ranges))
    if len(ranges) < window:
        return result
    previous = math.fsum(ranges[:window]) / window
    result.append(previous)
    for true_range in ranges[window:]:
        previous = (previous * (window - 1) + true_range) / window
        result.append(previous)
    return result


def bollinger_bands(
    prices: Iterable[float], window: int = 20, *, deviations: float = 2.0
) -> BollingerBands:
    """SMA plus/minus deviations times population rolling price deviation."""
    _window(window)
    if not math.isfinite(deviations) or deviations < 0:
        raise ValueError("deviations must be finite and nonnegative")
    observations = _positive_prices(prices)
    middle = simple_moving_average(observations, window)
    dispersions = rolling_standard_deviation(observations, window, ddof=0)
    upper = [None if center is None else center + deviations * spread
             for center, spread in zip(middle, dispersions)]
    lower = [None if center is None else center - deviations * spread
             for center, spread in zip(middle, dispersions)]
    return BollingerBands(middle, upper, lower)


def moving_average_convergence_divergence(
    prices: Iterable[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> MACD:
    """SMA-seeded fast/slow EMAs, then SMA-seeded EMA of the MACD line."""
    _window(fast)
    _window(slow)
    _window(signal)
    if fast >= slow:
        raise ValueError("fast must be less than slow")
    observations = _positive_prices(prices)
    fast_values = exponential_moving_average(observations, fast)
    slow_values = exponential_moving_average(observations, slow)
    line = [None if slower is None else faster - slower
            for faster, slower in zip(fast_values, slow_values)]
    first = min(slow - 1, len(line))
    valid_line = [value for value in line[first:] if value is not None]
    signal_values = [None] * first + exponential_moving_average(valid_line, signal)
    histogram = [None if average is None else value - average
                 for value, average in zip(line, signal_values)]
    return MACD(line, signal_values, histogram)


def rolling_volatility(
    prices: Iterable[float], window: int, *, periods_per_year: float
) -> list[float | None]:
    """Sample std of window simple returns times sqrt(explicit frequency)."""
    _window(window)
    if window < 2:
        raise ValueError("window must be at least two returns")
    if not math.isfinite(periods_per_year) or periods_per_year <= 0:
        raise ValueError("periods_per_year must be finite and positive")
    observations = _positive_prices(prices)
    if not observations:
        return []
    deviations = rolling_standard_deviation(arithmetic_returns(observations), window)
    return [None] + [None if value is None else value * math.sqrt(periods_per_year)
                     for value in deviations]


def rolling_z_score(prices: Iterable[float], window: int) -> list[float | None]:
    """Current price's population Z-score in its trailing full window."""
    _window(window)
    return rolling_z_scores(_positive_prices(prices), window)


def rate_of_change(prices: Iterable[float], window: int) -> list[float | None]:
    """Fractional price change versus the price window observations ago."""
    _window(window)
    observations = _positive_prices(prices)
    return [None if i < window else price / observations[i - window] - 1
            for i, price in enumerate(observations)]


def donchian_channels(candles: Iterable[Candle], window: int) -> DonchianChannels:
    """Highest high and lowest low in the current inclusive candle window."""
    _window(window)
    observations = _candles(candles)
    upper = [None if i + 1 < window else max(c.high for c in observations[i + 1 - window:i + 1])
             for i in range(len(observations))]
    lower = [None if i + 1 < window else min(c.low for c in observations[i + 1 - window:i + 1])
             for i in range(len(observations))]
    return DonchianChannels(upper, lower)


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
    _window(lookback)
    observations = _candles(candles)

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
