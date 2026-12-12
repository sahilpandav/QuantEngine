"""Common loading interface for existing market-data sources."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import date, datetime, timezone
from pathlib import Path
from typing import TypedDict

from quantengine.binance import fetch_binance_history, fetch_binance_klines
from quantengine.cache import cached_binance_history
from quantengine.data import Candle, load_ohlcv_csv
from quantengine.storage import load_parquet
from quantengine.yahoo import YahooDailyData, fetch_yahoo_daily
from quantengine.yahoo_cache import cached_yahoo_daily


class ProviderRequestData(TypedDict):
    source: str
    mode: str
    parameters: dict[str, str]
    price_adjustment: str


@dataclass(frozen=True)
class ProviderRequest:
    """Source settings requested by a provider, separate from candle content."""

    source: str
    mode: str
    parameters: tuple[tuple[str, str], ...]
    price_adjustment: str

    def to_dict(self) -> ProviderRequestData:
        """Return a JSON-compatible description of the requested data source."""
        return {
            "source": self.source,
            "mode": self.mode,
            "parameters": dict(self.parameters),
            "price_adjustment": self.price_adjustment,
        }


class MarketDataProvider(ABC):
    """Return validated, chronological candles from one configured source.

    An empty result is allowed. The provider does not invent missing candles.
    A CSV import cannot determine whether its last candle is still forming.
    """

    @abstractmethod
    def load(self) -> list[Candle]:
        """Load candles using this provider's source-specific configuration."""

    @abstractmethod
    def describe_request(self) -> ProviderRequest:
        """Describe requested source settings without claiming a fetch occurred."""


@dataclass(frozen=True)
class CsvProvider(MarketDataProvider):
    path: str | Path

    def load(self) -> list[Candle]:
        return load_ohlcv_csv(self.path)

    def describe_request(self) -> ProviderRequest:
        return ProviderRequest("csv", "file", (("path", str(self.path)),), "unknown")


@dataclass(frozen=True)
class ParquetProvider(MarketDataProvider):
    path: str | Path

    def load(self) -> list[Candle]:
        return load_parquet(self.path)

    def describe_request(self) -> ProviderRequest:
        return ProviderRequest("parquet", "file", (("path", str(self.path)),), "unknown")


@dataclass(frozen=True)
class YahooDailyProvider(MarketDataProvider):
    symbol: str
    start: date
    end: date
    auto_adjust: bool = True
    cache_dir: str | Path | None = None
    refresh: bool = False

    def load_dataset(self) -> YahooDailyData:
        """Load bars and action records; `load` exposes the common candle API."""
        if self.cache_dir is None:
            if self.refresh:
                raise ValueError("refresh requires a cache directory")
            return fetch_yahoo_daily(self.symbol, self.start, self.end,
                                     auto_adjust=self.auto_adjust)
        return cached_yahoo_daily(
            self.symbol, self.start, self.end, self.cache_dir,
            auto_adjust=self.auto_adjust, refresh=self.refresh,
        )

    def load(self) -> list[Candle]:
        return self.load_dataset().candles

    def describe_request(self) -> ProviderRequest:
        parameters = [
            ("symbol", self.symbol), ("interval", "1d"),
            ("start", self.start.isoformat()), ("end_exclusive", self.end.isoformat()),
        ]
        if self.cache_dir is not None:
            parameters.extend((("cache_dir", str(self.cache_dir)),
                               ("refresh_requested", str(self.refresh).lower())))
        return ProviderRequest(
            "yahoo_finance", "daily_history", tuple(parameters),
            "yahoo_split_dividend_adjusted_ohlc" if self.auto_adjust else "yahoo_split_adjusted_ohlc",
        )


@dataclass(frozen=True)
class BinanceRecentProvider(MarketDataProvider):
    symbol: str
    interval: str = "1d"
    limit: int = 500

    def load(self) -> list[Candle]:
        return fetch_binance_klines(self.symbol, self.interval, self.limit)

    def describe_request(self) -> ProviderRequest:
        return ProviderRequest(
            "binance_spot", "recent",
            (("symbol", self.symbol), ("interval", self.interval),
             ("limit", str(self.limit))),
            "raw_spot_ohlcv",
        )


@dataclass(frozen=True)
class BinanceHistoryProvider(MarketDataProvider):
    symbol: str
    interval: str
    start: datetime
    end: datetime
    cache_dir: str | Path | None = None
    refresh: bool = False

    def load(self) -> list[Candle]:
        if self.cache_dir is None:
            if self.refresh:
                raise ValueError("refresh requires a cache directory")
            return fetch_binance_history(self.symbol, self.interval, self.start, self.end)
        return cached_binance_history(
            self.symbol, self.interval, self.start, self.end,
            self.cache_dir, refresh=self.refresh,
        )

    def describe_request(self) -> ProviderRequest:
        parameters = [
            ("symbol", self.symbol), ("interval", self.interval),
            ("start_utc", _utc_isoformat(self.start)),
            ("end_utc", _utc_isoformat(self.end)),
        ]
        if self.cache_dir is not None:
            parameters.extend((
                ("cache_dir", str(self.cache_dir)),
                ("refresh_requested", str(self.refresh).lower()),
            ))
        return ProviderRequest(
            "binance_spot", "history", tuple(parameters), "raw_spot_ohlcv",
        )


def _utc_isoformat(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("historical request dates must include a timezone")
    return value.astimezone(timezone.utc).isoformat()
