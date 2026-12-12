"""Validated OHLCV candles and a local CSV data source."""

import csv
import math
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path


@dataclass(frozen=True)
class Candle:
    """One completed OHLCV interval with a UTC timestamp."""

    timestamp: datetime
    open: float
    high: float
    low: float
    close: float
    volume: float


@dataclass(frozen=True)
class IntervalGap:
    """Observed UTC timestamp later than the next expected fixed interval."""

    previous: datetime
    expected: datetime
    observed: datetime


def find_interval_gaps(candles: Iterable[Candle], interval: timedelta) -> list[IntervalGap]:
    """Report gaps for a fixed, continuous UTC candle schedule without filling them.

    The caller must know that this interval is appropriate for the market.
    Exchange closures and variable-length calendar periods require a separate
    market calendar and are not inferred here.
    """
    if not isinstance(interval, timedelta) or interval <= timedelta(0):
        raise ValueError("interval must be a positive timedelta")

    gaps: list[IntervalGap] = []
    previous: datetime | None = None
    for candle in candles:
        timestamp = candle.timestamp
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("candle timestamps must include a timezone")
        current = timestamp.astimezone(timezone.utc)
        if previous is not None:
            if current <= previous:
                raise ValueError("candle timestamps must be strictly increasing")
            expected = previous + interval
            if current < expected:
                raise ValueError("candle timestamps are closer than the expected interval")
            if current > expected:
                gaps.append(IntervalGap(previous, expected, current))
        previous = current
    return gaps


def load_ohlcv_csv(path: str | Path) -> list[Candle]:
    """Load chronological OHLCV rows, rejecting malformed or inconsistent data.

    Required columns: timestamp, open, high, low, close, volume. Timestamps
    must be ISO 8601 with an explicit UTC offset. Missing intervals are not
    inferred because no market calendar or timeframe is supplied here.
    """
    candles: list[Candle] = []
    required = {"timestamp", "open", "high", "low", "close", "volume"}
    with Path(path).open("r", encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None or not required.issubset(reader.fieldnames):
            raise ValueError(f"CSV must contain columns: {', '.join(sorted(required))}")
        for line_number, row in enumerate(reader, start=2):
            try:
                timestamp = datetime.fromisoformat(row["timestamp"])
                if timestamp.tzinfo is None or timestamp.utcoffset() is None:
                    raise ValueError("timestamp must include a UTC offset")
                timestamp = timestamp.astimezone(timezone.utc)
                prices = {name: float(row[name]) for name in ("open", "high", "low", "close")}
                volume = float(row["volume"])
                if any(not math.isfinite(value) or value <= 0 for value in prices.values()):
                    raise ValueError("prices must be finite and positive")
                if not math.isfinite(volume) or volume < 0:
                    raise ValueError("volume must be finite and nonnegative")
                if prices["high"] < max(prices["open"], prices["low"], prices["close"]):
                    raise ValueError("high is below another price")
                if prices["low"] > min(prices["open"], prices["high"], prices["close"]):
                    raise ValueError("low is above another price")
                if candles and timestamp <= candles[-1].timestamp:
                    raise ValueError("timestamps must be strictly increasing and unique")
                candles.append(Candle(timestamp=timestamp, volume=volume, **prices))
            except (TypeError, KeyError, ValueError) as error:
                raise ValueError(f"Invalid OHLCV data on CSV line {line_number}: {error}") from error
    return candles
