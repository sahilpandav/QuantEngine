"""Basic discrete expectation and a parametric normal model."""

import math
from collections.abc import Iterable

from quantengine.statistics import _paired


def expected_value(outcomes: Iterable[float], probabilities: Iterable[float]) -> float:
    """Sum outcome times probability for a complete discrete distribution."""
    values, weights = _paired(outcomes, probabilities)
    if any(weight < 0 for weight in weights) or not math.isclose(
        math.fsum(weights), 1.0, rel_tol=0.0, abs_tol=1e-12
    ):
        raise ValueError("probabilities must be nonnegative and sum to one")
    return math.fsum(value * weight for value, weight in zip(values, weights))


def _normal_parameters(x: float, mu: float, sigma: float) -> None:
    if not all(math.isfinite(value) for value in (x, mu, sigma)) or sigma <= 0:
        raise ValueError("x and mu must be finite; sigma must be finite and positive")


def normal_pdf(x: float, mu: float = 0.0, sigma: float = 1.0) -> float:
    """Density at x under a normal model; a density is not a point probability."""
    _normal_parameters(x, mu, sigma)
    z = (x - mu) / sigma
    return math.exp(-0.5 * z * z) / (sigma * math.sqrt(2 * math.pi))


def normal_cdf(x: float, mu: float = 0.0, sigma: float = 1.0) -> float:
    """Normal-model probability of a value at or below x."""
    _normal_parameters(x, mu, sigma)
    return 0.5 * math.erfc(-(x - mu) / (sigma * math.sqrt(2)))
