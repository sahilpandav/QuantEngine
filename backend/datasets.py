"""Immutable, content-addressed snapshots for a single local workspace."""

import csv
import hashlib
from datetime import UTC, datetime, time, timedelta
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from threading import Lock

from fastapi import HTTPException

from quantengine.data import Candle, find_interval_gaps, load_ohlcv_csv
from quantengine.dataset import summarize_candles
from quantengine.providers import BinanceHistoryProvider, YahooDailyProvider

from .schemas import Config, Dataset, Download, Interval

MINUTES = {"1d": 1440, "1h": 60, "15m": 15, "5m": 5, "1m": 1}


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


class Catalog:
    def __init__(self, max_bars: int, capacity: int):
        self.max_bars = max_bars
        self.capacity = capacity
        self.lock = Lock()
        self.items: dict[str, tuple[Dataset, list[Candle]]] = {}
        path = Path(__file__).resolve().parents[1] / "examples" / "sample_prices.csv"
        self.add("DEMO", "fictional", "1d", "unknown", load_ohlcv_csv(path))

        if max_bars >= 180 and capacity > 1:
            self.add("SYNTH", "fictional", "1d", "unknown", synthetic_candles())

    def add(
        self,
        symbol: str,
        provider: str,
        interval: Interval,
        adjustment: str,
        bars: list[Candle],
        request: Download | None = None,
    ) -> Dataset:
        if not 2 <= len(bars) <= self.max_bars:
            raise ValueError(f"Expected 2 to {self.max_bars} completed bars")
        summary = summarize_candles(bars)
        gaps = None
        if provider != "yahoo":
            gaps = len(find_interval_gaps(bars, timedelta(minutes=MINUTES[interval])))
        identity = f"{symbol}|{provider}|{interval}|{adjustment}|{summary.content_sha256}|{request}"
        key = hashlib.sha256(identity.encode()).hexdigest()
        meta = Dataset(
            id=key,
            symbol=symbol,
            interval=interval,
            provider=provider,
            summary=summary,
            adjustment=adjustment,
            gaps=gaps,
            request=request,
        )
        with self.lock:
            if key not in self.items and len(self.items) >= self.capacity:
                raise HTTPException(
                    409, "Dataset capacity reached. Restart the local session."
                )
            self.items[key] = (meta, bars)
        return meta

    def datasets(self) -> list[Dataset]:
        with self.lock:
            return [meta for meta, _ in self.items.values()]

    def get(self, key: str) -> tuple[Dataset, list[Candle]]:
        with self.lock:
            if key not in self.items:
                raise HTTPException(404, "Unknown dataset. Reimport the original data.")
            return self.items[key]

    def select(self, config: Config) -> tuple[list[Dataset], dict[str, list[Candle]]]:
        sources = []
        data = {}
        for key in config.datasets:
            meta, candles = self.get(key)
            if meta.symbol in data:
                raise ValueError("Use only one dataset per symbol")
            if sources and sources[0].interval != meta.interval:
                raise ValueError("Use the same interval across assets")
            bars = [
                bar
                for bar in candles
                if (not config.start or bar.timestamp.date() >= config.start)
                and (not config.end or bar.timestamp.date() <= config.end)
            ]
            if len(bars) < 2:
                raise ValueError(f"Select at least two bars for {meta.symbol}")
            sources.append(meta)
            data[meta.symbol] = bars
        if sum(map(len, data.values())) > self.max_bars:
            raise ValueError(f"Limit the run to {self.max_bars} total bars")
        return sources, data

    def upload(self, symbol: str, interval: Interval, body: bytes) -> Dataset:
        # Never use a caller-supplied file name or path.
        with TemporaryDirectory() as directory:
            path = Path(directory) / "prices.csv"
            path.write_bytes(body)
            try:
                bars = load_ohlcv_csv(path)
            except (csv.Error, UnicodeError, OverflowError) as exc:
                raise ValueError("Invalid UTF-8 OHLCV CSV") from exc
        return self.add(symbol, "csv", interval, "unknown", bars)

    def download(self, spec: Download) -> Dataset:
        days = (spec.end - spec.start).days + 1
        count = days * 1440 // MINUTES[spec.interval]
        if days < 1 or count > self.max_bars or spec.end >= datetime.now(UTC).date():
            raise ValueError(
                f"Select past dates covering at most {self.max_bars} intervals"
            )
        end = spec.end + timedelta(days=1)
        if spec.provider == "yahoo":
            if spec.interval != "1d":
                raise ValueError("Yahoo supports daily bars only")
            source = YahooDailyProvider(spec.symbol, spec.start, end, spec.adjusted)
        else:
            if spec.adjusted or not spec.symbol.isalnum():
                raise ValueError("Use a raw Binance spot pair such as BTCUSDT")
            source = BinanceHistoryProvider(
                spec.symbol,
                spec.interval,
                datetime.combine(spec.start, time.min, UTC),
                datetime.combine(end, time.min, UTC),
            )
        try:
            bars = source.load()
        except Exception as exc:
            raise HTTPException(
                502, "Provider failed. Check the symbol and dates."
            ) from exc
        return self.add(
            spec.symbol,
            spec.provider,
            spec.interval,
            source.describe_request().price_adjustment,
            bars,
            spec,
        )
