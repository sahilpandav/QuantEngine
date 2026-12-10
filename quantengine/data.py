"""Validated OHLCV candles and a local CSV data source."""

import csv
import math
from dataclasses import dataclass
from datetime import datetime, timezone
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
