"""Small, explicit statistical calculations for research education."""

import math
from collections.abc import Iterable


def _observations(values: Iterable[float]) -> list[float]:
    observations = list(values)
    if not observations:
        raise ValueError("At least one observation is required")
    if any(not math.isfinite(value) for value in observations):
        raise ValueError("Observations must be finite")
    return observations


def mean(values: Iterable[float]) -> float:
    """Return the arithmetic mean of at least one finite observation."""
    observations = _observations(values)
    return math.fsum(observations) / len(observations)


def variance(values: Iterable[float], *, ddof: int = 1) -> float:
    """Return variance, using n - ddof as the denominator.

    ddof=1 gives sample variance; ddof=0 gives population variance.
    """
    if ddof not in (0, 1):
        raise ValueError("ddof must be 0 or 1")
    observations = _observations(values)
    if len(observations) <= ddof:
        raise ValueError("More observations are required for this ddof")
    center = math.fsum(observations) / len(observations)
    squared_deviations = math.fsum((value - center) ** 2 for value in observations)
    return squared_deviations / (len(observations) - ddof)


def standard_deviation(values: Iterable[float], *, ddof: int = 1) -> float:
    """Return the square root of variance in the observations' units."""
    return math.sqrt(variance(values, ddof=ddof))
