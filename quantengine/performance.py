"""Performance measures calculated from chronological portfolio equity."""

import math
from collections.abc import Iterable


def drawdown_series(equity: Iterable[float]) -> list[float]:
    """Return each equity value's decimal change from its prior peak.

    Values are zero at a new peak and negative below it. The starting equity
    must be positive; later values may be zero for a complete loss.
    """
    values = list(equity)
    if not values:
        return []
    if not math.isfinite(values[0]) or values[0] <= 0:
        raise ValueError("starting equity must be finite and positive")
    if any(not math.isfinite(value) or value < 0 for value in values[1:]):
        raise ValueError("later equity values must be finite and nonnegative")

    peak = values[0]
    drawdowns: list[float] = []
    for value in values:
        peak = max(peak, value)
        drawdowns.append(value / peak - 1.0)
    return drawdowns


def maximum_drawdown(equity: Iterable[float]) -> float:
    """Return the largest peak-to-trough loss as a nonnegative decimal."""
    drawdowns = drawdown_series(equity)
    if not drawdowns:
        raise ValueError("at least one equity value is required")
    return -min(drawdowns)
