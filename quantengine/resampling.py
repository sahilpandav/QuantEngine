"""Conservative fixed-duration OHLCV aggregation for continuous markets."""

from collections.abc import Iterable
from datetime import datetime, timedelta, timezone

from quantengine.data import Candle
from quantengine.dataset import summarize_candles


def resample_fixed(
    candles: Iterable[Candle], source_interval: timedelta,
    target_interval: timedelta,
) -> list[Candle]:
    """Aggregate complete UTC buckets; reject gaps and partial buckets.

    Intended for continuous markets such as Binance Spot. Exchange-session
    daily bars need calendar-aware grouping instead of elapsed UTC durations.
    """
    source_seconds = source_interval.total_seconds()
    target_seconds = target_interval.total_seconds()
    if (source_seconds <= 0 or target_seconds <= source_seconds
            or target_seconds % source_seconds != 0):
        raise ValueError("target interval must be a larger whole multiple of source interval")
    rows = list(candles)
    summarize_candles(rows)
    if not rows:
        return []
    epoch = datetime(1970, 1, 1, tzinfo=timezone.utc)
    bucket_size = int(target_seconds / source_seconds)
    result: list[Candle] = []
    for start in range(0, len(rows), bucket_size):
        group = rows[start:start + bucket_size]
        first_time = group[0].timestamp.astimezone(timezone.utc)
        elapsed = (first_time - epoch).total_seconds()
        if len(group) != bucket_size or elapsed % target_seconds != 0:
            raise ValueError("resampling requires complete, UTC-aligned buckets")
        for offset, candle in enumerate(group):
            if candle.timestamp.astimezone(timezone.utc) != first_time + offset * source_interval:
                raise ValueError("resampling found a missing or misaligned source candle")
        result.append(Candle(
            first_time, group[0].open, max(item.high for item in group),
            min(item.low for item in group), group[-1].close,
            sum(item.volume for item in group),
        ))
    return result
