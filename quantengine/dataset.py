"""Deterministic summaries of validated OHLCV candle content."""

import hashlib
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone

from quantengine.data import Candle


@dataclass(frozen=True)
class DatasetSummary:
    candle_count: int
    first_timestamp: datetime | None
    last_timestamp: datetime | None
    content_sha256: str


def summarize_candles(candles: Iterable[Candle]) -> DatasetSummary:
    """Describe candle content with a stable, versioned SHA-256 fingerprint.

    Timestamps are normalized to UTC. Float values use their exact hexadecimal
    representation, so CSV round-trips preserve the fingerprint. The hash
    identifies these candle values, not their source, symbol, or quality.
    """
    digest = hashlib.sha256(b"quantengine-ohlcv-v1\n")
    first: datetime | None = None
    last: datetime | None = None
    count = 0
    for index, candle in enumerate(candles):
        timestamp = candle.timestamp
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError(f"candle {index} timestamp must include a timezone")
        current = timestamp.astimezone(timezone.utc)
        if last is not None and current <= last:
            raise ValueError(f"candle {index} timestamps must be strictly increasing")

        opened, high, low, close, volume = (
            float(candle.open), float(candle.high), float(candle.low),
            float(candle.close), float(candle.volume),
        )
        if (any(not math.isfinite(value) for value in (opened, high, low, close, volume))
                or min(opened, high, low, close) <= 0 or volume < 0
                or high < max(opened, low, close)
                or low > min(opened, high, close)):
            raise ValueError(f"candle {index} has invalid OHLCV values")

        row = "\t".join((
            current.isoformat(), opened.hex(), high.hex(), low.hex(),
            close.hex(), volume.hex(),
        )) + "\n"
        digest.update(row.encode("ascii"))
        if first is None:
            first = current
        last = current
        count += 1

    return DatasetSummary(count, first, last, digest.hexdigest())
