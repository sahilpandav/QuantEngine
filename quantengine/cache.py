"""Explicit local snapshots of Binance historical candles."""

import csv
import hashlib
import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from quantengine.binance import _validate_request, fetch_binance_history
from quantengine.data import Candle, load_ohlcv_csv


def cached_binance_history(
    symbol: str,
    interval: str,
    start: datetime,
    end: datetime,
    cache_dir: str | Path,
    *,
    refresh: bool = False,
) -> list[Candle]:
    """Load an exact-range CSV snapshot, or fetch and save it.

    Snapshots do not expire automatically. Set refresh=True to download again,
    especially for ranges near the present whose candles may still be forming.
    """
    _validate_request(symbol, interval, 1000)
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must include a timezone")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("end must include a timezone")
    if start >= end:
        raise ValueError("start must be before end")

    key = json.dumps([
        "binance-spot-v1", symbol, interval,
        start.astimezone(timezone.utc).isoformat(),
        end.astimezone(timezone.utc).isoformat(),
    ])
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]
    path = Path(cache_dir) / f"{symbol}-{interval}-{digest}.csv"
    if path.exists() and not refresh:
        return load_ohlcv_csv(path)

    candles = fetch_binance_history(symbol, interval, start, end)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="", dir=path.parent,
            prefix=".quantengine-", suffix=".csv", delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            writer = csv.writer(temporary)
            writer.writerow(("timestamp", "open", "high", "low", "close", "volume"))
            for candle in candles:
                writer.writerow((
                    candle.timestamp.isoformat(), candle.open, candle.high,
                    candle.low, candle.close, candle.volume,
                ))
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
    return candles
