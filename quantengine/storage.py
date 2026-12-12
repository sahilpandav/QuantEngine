"""Validated Parquet snapshots for completed OHLCV candles."""

import os
import tempfile
from collections.abc import Iterable
from datetime import timezone
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from quantengine.data import Candle
from quantengine.dataset import summarize_candles

_SCHEMA = pa.schema([
    ("timestamp", pa.timestamp("us", tz="UTC")),
    ("open", pa.float64()), ("high", pa.float64()),
    ("low", pa.float64()), ("close", pa.float64()),
    ("volume", pa.float64()),
])


def save_parquet(path: str | Path, candles: Iterable[Candle]) -> None:
    """Atomically save validated candles with a fixed UTC/float64 schema."""
    rows = list(candles)
    summarize_candles(rows)
    table = pa.Table.from_pylist([
        {
            "timestamp": candle.timestamp.astimezone(timezone.utc),
            "open": candle.open, "high": candle.high, "low": candle.low,
            "close": candle.close, "volume": candle.volume,
        }
        for candle in rows
    ], schema=_SCHEMA)
    destination = Path(path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=destination.parent, prefix=".quantengine-", suffix=".parquet",
            delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
        pq.write_table(table, temporary_path)
        os.replace(temporary_path, destination)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def load_parquet(path: str | Path) -> list[Candle]:
    """Read only QuantEngine's expected schema, then revalidate content."""
    table = pq.read_table(path)
    if not table.schema.equals(_SCHEMA, check_metadata=False):
        raise ValueError("Parquet OHLCV schema does not match QuantEngine's schema")
    candles = [Candle(**row) for row in table.to_pylist()]
    summarize_candles(candles)
    return candles
