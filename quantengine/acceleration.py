"""Array drawdowns with an optional compiled single-pass kernel."""

from functools import lru_cache
from typing import Literal

import numpy as np
from numpy.typing import ArrayLike, NDArray


def _scan(values: NDArray[np.float64]) -> NDArray[np.float64]:
    result = np.empty_like(values)
    peak = values[0]
    for index, value in enumerate(values):
        peak = max(peak, value)
        result[index] = value / peak - 1.0
    return result


@lru_cache(maxsize=1)
def _compiled():
    try:
        from numba import njit
    except ImportError as error:
        raise ImportError("Install quantengine[performance] for Numba") from error
    return njit(_scan)


def drawdown_array(
    equity: ArrayLike, *, engine: Literal["numpy", "numba"] = "numpy"
) -> NDArray[np.float64]:
    """Same peak and total-loss conventions as performance.drawdown_series."""
    if engine not in ("numpy", "numba"):
        raise ValueError("Choose numpy or numba")
    values = np.asarray(equity, dtype=np.float64)
    if values.ndim != 1:
        raise ValueError("Expected one equity path")
    if not values.size:
        return values.copy()
    if values[0] <= 0 or not np.isfinite(values).all() or np.any(values < 0):
        raise ValueError("Equity must be finite and nonnegative with a positive start")
    if engine == "numba":
        return _compiled()(values)
    peaks = np.maximum.accumulate(values)
    # Reuse the temporary array for the result. The input stays untouched.
    np.divide(values, peaks, out=peaks)
    peaks -= 1.0
    return peaks
