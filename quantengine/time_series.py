"""Causal rolling and exponentially weighted calculations."""

import math
from collections.abc import Iterable

from quantengine.statistics import _observations, mean, standard_deviation


def _window_size(window: int) -> None:
    if isinstance(window, bool) or not isinstance(window, int) or window <= 0:
        raise ValueError("window must be a positive integer")


def rolling_mean(values: Iterable[float], window: int) -> list[float | None]:
    """Use the current and preceding window-1 values; None during warm-up."""
    _window_size(window)
    observations = list(values)
    if any(not math.isfinite(value) for value in observations):
        raise ValueError("Observations must be finite")
    return [None if i + 1 < window else mean(observations[i + 1 - window:i + 1])
            for i in range(len(observations))]


def rolling_standard_deviation(
    values: Iterable[float], window: int, *, ddof: int = 1
) -> list[float | None]:
    """Rolling standard deviation; each full window needs more than ddof rows."""
    _window_size(window)
    if ddof not in (0, 1) or window <= ddof:
        raise ValueError("ddof must be 0 or 1 and window must exceed ddof")
    observations = list(values)
    if any(not math.isfinite(value) for value in observations):
        raise ValueError("Observations must be finite")
    return [None if i + 1 < window else standard_deviation(
        observations[i + 1 - window:i + 1], ddof=ddof)
        for i in range(len(observations))]


def z_scores(values: Iterable[float], *, ddof: int = 0) -> list[float]:
    """Standardize one complete sample; a constant sample is undefined."""
    observations = _observations(values)
    center = mean(observations)
    scale = standard_deviation(observations, ddof=ddof)
    if scale == 0:
        raise ValueError("z-score is undefined for a constant series")
    return [(value - center) / scale for value in observations]


def rolling_z_scores(values: Iterable[float], window: int) -> list[float | None]:
    """Population z-score versus the current full window; zero scale is None."""
    _window_size(window)
    observations = list(values)
    if any(not math.isfinite(value) for value in observations):
        raise ValueError("Observations must be finite")
    result: list[float | None] = []
    for i, value in enumerate(observations):
        if i + 1 < window:
            result.append(None)
            continue
        sample = observations[i + 1 - window:i + 1]
        center = mean(sample)
        scale = standard_deviation(sample, ddof=0)
        result.append(None if scale == 0 else (value - center) / scale)
    return result


def _weight(alpha: float) -> None:
    if not math.isfinite(alpha) or not 0 < alpha <= 1:
        raise ValueError("alpha must be finite and in (0, 1]")


def exponentially_weighted_mean(values: Iterable[float], alpha: float) -> list[float]:
    """Recursive EW mean, seeded at the first observation (adjust=False)."""
    _weight(alpha)
    observations = list(values)
    if any(not math.isfinite(value) for value in observations):
        raise ValueError("Observations must be finite")
    result: list[float] = []
    for value in observations:
        result.append(value if not result else alpha * value + (1 - alpha) * result[-1])
    return result


def exponentially_weighted_variance(values: Iterable[float], alpha: float) -> list[float]:
    """Uncorrected recursive EW population variance, seeded at zero."""
    _weight(alpha)
    observations = list(values)
    if any(not math.isfinite(value) for value in observations):
        raise ValueError("Observations must be finite")
    if not observations:
        return []
    center, variance = observations[0], 0.0
    result = [variance]
    for value in observations[1:]:
        difference = value - center
        variance = (1 - alpha) * (variance + alpha * difference * difference)
        center += alpha * difference
        result.append(variance)
    return result
