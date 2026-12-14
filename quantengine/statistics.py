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


def median(values: Iterable[float]) -> float:
    """Return the middle observation, averaging the two middle values if even."""
    observations = sorted(_observations(values))
    middle = len(observations) // 2
    if len(observations) % 2:
        return observations[middle]
    return (observations[middle - 1] + observations[middle]) / 2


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


def _paired(x: Iterable[float], y: Iterable[float]) -> tuple[list[float], list[float]]:
    left, right = _observations(x), _observations(y)
    if len(left) != len(right):
        raise ValueError("paired series must have equal length")
    return left, right


def covariance(x: Iterable[float], y: Iterable[float], *, ddof: int = 1) -> float:
    """Return covariance of aligned observations, with sample ddof by default."""
    if ddof not in (0, 1):
        raise ValueError("ddof must be 0 or 1")
    left, right = _paired(x, y)
    if len(left) <= ddof:
        raise ValueError("More paired observations are required for this ddof")
    left_mean, right_mean = mean(left), mean(right)
    products = math.fsum(
        (a - left_mean) * (b - right_mean) for a, b in zip(left, right)
    )
    return products / (len(left) - ddof)


def correlation(x: Iterable[float], y: Iterable[float]) -> float:
    """Return Pearson correlation of aligned pairs; reject constant series."""
    left, right = _paired(x, y)
    if len(left) < 2:
        raise ValueError("At least two paired observations are required")
    left_mean, right_mean = mean(left), mean(right)
    dx = [value - left_mean for value in left]
    dy = [value - right_mean for value in right]
    denominator = math.sqrt(math.fsum(v * v for v in dx) * math.fsum(v * v for v in dy))
    if denominator == 0:
        raise ValueError("correlation is undefined for a constant series")
    return math.fsum(a * b for a, b in zip(dx, dy)) / denominator
