"""Return calculations for chronological price observations."""

import math
from collections.abc import Iterable


def arithmetic_returns(prices: Iterable[float]) -> list[float]:
    """Calculate simple returns between consecutive, positive prices.

    The first price has no preceding observation, so N prices produce N-1
    returns. Prices must already be in chronological order and represent a
    consistent adjustment policy.
    """
    observations = list(prices)
    if any(not math.isfinite(price) or price <= 0 for price in observations):
        raise ValueError("Prices must be finite and greater than zero")

    return [
        (current - previous) / previous
        for previous, current in zip(observations, observations[1:])
    ]


def log_returns(prices: Iterable[float]) -> list[float]:
    """Calculate natural-log returns between consecutive positive prices.

    Consecutive log returns add to the log return over the full interval.
    Prices must be chronological and use a consistent adjustment policy.
    """
    observations = list(prices)
    if any(not math.isfinite(price) or price <= 0 for price in observations):
        raise ValueError("Prices must be finite and greater than zero")

    return [
        math.log(current) - math.log(previous)
        for previous, current in zip(observations, observations[1:])
    ]


def cumulative_returns(returns: Iterable[float]) -> list[float]:
    """Compound decimal period returns into a cumulative return series.

    Each output is the growth of one initial unit through that period.
    Returns must be chronological and finite. A return below -1 is accepted
    mathematically; its financial meaning depends on the portfolio model.
    """
    growth = 1.0
    result: list[float] = []
    for period_return in returns:
        if not math.isfinite(period_return):
            raise ValueError("Returns must be finite")
        growth *= 1.0 + period_return
        result.append(growth - 1.0)
    return result


def compound_value(initial_value: float, returns: Iterable[float]) -> float:
    """Apply chronological simple returns to nonnegative invested wealth.

    Period returns below -100% require a different leverage/accounting model.
    Cash flows, fees, and distributions must already be reflected in returns.
    """
    if not math.isfinite(initial_value) or initial_value < 0:
        raise ValueError("initial_value must be finite and nonnegative")
    value = initial_value
    for period_return in returns:
        if not math.isfinite(period_return) or period_return < -1:
            raise ValueError("returns must be finite and at least -1")
        value *= 1 + period_return
    return value
