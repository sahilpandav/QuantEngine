"""Explicit-frequency historical return and volatility estimates."""

import math
from collections.abc import Iterable

from quantengine.statistics import _observations, mean, standard_deviation


def _periods(periods_per_year: float) -> None:
    if not math.isfinite(periods_per_year) or periods_per_year <= 0:
        raise ValueError("periods_per_year must be finite and positive")


def annualized_arithmetic_return(
    period_returns: Iterable[float], periods_per_year: float
) -> float:
    """Arithmetic mean period return times explicitly supplied yearly frequency."""
    _periods(periods_per_year)
    return mean(period_returns) * periods_per_year


def annualized_geometric_return(
    period_returns: Iterable[float], periods_per_year: float
) -> float:
    """Compound equally spaced periods and scale their geometric growth."""
    _periods(periods_per_year)
    returns = _observations(period_returns)
    if any(value < -1 for value in returns):
        raise ValueError("returns below -1 require a leverage/accounting model")
    if -1 in returns:
        return -1.0
    log_growth = math.fsum(math.log1p(value) for value in returns)
    return math.expm1(log_growth * periods_per_year / len(returns))


def annualized_volatility(
    period_returns: Iterable[float], periods_per_year: float, *, ddof: int = 1
) -> float:
    """Historical period-return standard deviation scaled by sqrt(frequency)."""
    _periods(periods_per_year)
    return standard_deviation(period_returns, ddof=ddof) * math.sqrt(periods_per_year)
