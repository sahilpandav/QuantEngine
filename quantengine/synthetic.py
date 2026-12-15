"""Deterministic fictional bars shared by the workspace and benchmarks."""

from datetime import UTC, datetime, timedelta
from random import Random

from .data import Candle


def synthetic_candles() -> list[Candle]:
    """Repeatable fictional daily series for chart and execution practice."""
    rng = Random(42)
    start = datetime(2025, 1, 1, tzinfo=UTC)
    price = 10000
    bars = []
    for day in range(180):
        change = rng.randint(-280, 280)
        close = price + change
        high = max(price, close) + rng.randint(10, 140)
        low = min(price, close) - rng.randint(10, 140)
        bars.append(
            Candle(
                start + timedelta(days=day),
                price / 100,
                high / 100,
                low / 100,
                close / 100,
                rng.randint(1000, 9000),
            )
        )
        price = close
    return bars
