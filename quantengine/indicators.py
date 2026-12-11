"""Indicators calculated from chronological price observations."""

import math
from collections.abc import Iterable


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
