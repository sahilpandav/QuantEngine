"""Common loading interface for existing market-data sources."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from quantengine.binance import fetch_binance_history, fetch_binance_klines
from quantengine.cache import cached_binance_history
from quantengine.data import Candle, load_ohlcv_csv


class MarketDataProvider(ABC):
    """Return validated, chronological candles from one configured source.

    An empty result is allowed. The provider does not invent missing candles.
    A CSV import cannot determine whether its last candle is still forming.
    """

    @abstractmethod
    def load(self) -> list[Candle]:
        """Load candles using this provider's source-specific configuration."""


@dataclass(frozen=True)
class CsvProvider(MarketDataProvider):
    path: str | Path

    def load(self) -> list[Candle]:
        return load_ohlcv_csv(self.path)


@dataclass(frozen=True)
class BinanceRecentProvider(MarketDataProvider):
    symbol: str
    interval: str = "1d"
    limit: int = 500

    def load(self) -> list[Candle]:
        return fetch_binance_klines(self.symbol, self.interval, self.limit)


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
