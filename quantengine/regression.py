"""Simple ordinary-least-squares regression on paired observations."""

import math
from collections.abc import Iterable
from dataclasses import dataclass

from quantengine.statistics import _paired, mean


@dataclass(frozen=True)
class LinearRegressionResult:
    slope: float
    intercept: float
    r_squared: float | None


def linear_regression(x: Iterable[float], y: Iterable[float]) -> LinearRegressionResult:
    """Fit y = intercept + slope*x; R² is undefined for constant y."""
    left, right = _paired(x, y)
    if len(left) < 2:
        raise ValueError("At least two paired observations are required")
    x_mean, y_mean = mean(left), mean(right)
    dx = [value - x_mean for value in left]
    xx = math.fsum(value * value for value in dx)
    if xx == 0:
        raise ValueError("slope is undefined for constant x")
    slope = math.fsum(a * (b - y_mean) for a, b in zip(dx, right)) / xx
    intercept = y_mean - slope * x_mean
    yy = math.fsum((value - y_mean) ** 2 for value in right)
    if yy == 0:
        r_squared = None
    else:
        residual = math.fsum(
            (observed - (intercept + slope * predictor)) ** 2
            for predictor, observed in zip(left, right)
        )
        r_squared = 1 - residual / yy
    return LinearRegressionResult(slope, intercept, r_squared)
