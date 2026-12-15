"""Portfolio diversification using only intervals with matching endpoints."""

import math
from dataclasses import dataclass
from statistics import correlation

from .data import Candle
from .portfolio import PortfolioSnapshot


@dataclass(frozen=True)
class Diversification:
    cash_weight: float | None
    concentration: float | None
    correlations: dict[str, dict[str, float | None]]
    observations: dict[str, dict[str, int]]


def diversification(
    data: dict[str, list[Candle]], last: PortfolioSnapshot
) -> Diversification:
    changes = {
        symbol: {
            (a.timestamp, b.timestamp): b.close / a.close - 1
            for a, b in zip(bars, bars[1:])
        }
        for symbol, bars in data.items()
    }
    correlations = {}
    observations = {}
    for symbol, left in changes.items():
        row = {}
        counts = {}
        for other, right in changes.items():
            keys = sorted(left.keys() & right.keys())
            counts[other] = len(keys)
            x = [left[k] for k in keys]
            y = [right[k] for k in keys]
            value = None
            if len(keys) >= 3 and min(x) != max(x) and min(y) != max(y):
                value = correlation(x, y)
            row[other] = value
        correlations[symbol] = row
        observations[symbol] = counts
    concentration = None
    if last.exposure > 0:
        concentration = math.fsum(
            (w / last.exposure) ** 2 for w in last.allocations.values()
        )
    return Diversification(
        last.cash / last.equity if last.equity else None,
        concentration,
        correlations,
        observations,
    )
