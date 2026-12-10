"""Public Binance Spot OHLCV market data provider."""

import json
import math
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen

from quantengine.data import Candle

_BASE_URL = "https://data-api.binance.vision/api/v3/klines"
_INTERVALS = {
    "1s", "1m", "3m", "5m", "15m", "30m", "1h", "2h", "4h", "6h",
    "8h", "12h", "1d", "3d", "1w", "1M",
}


def fetch_binance_klines(symbol: str, interval: str = "1d", limit: int = 500) -> list[Candle]:
    """Fetch one page of recent Binance Spot candles without an API key.

    The current, unfinished candle is excluded. This is a one-page request,
    not a complete historical download.
    """
    if not symbol.isascii() or not symbol.isalnum() or not symbol.isupper():
        raise ValueError("symbol must be an uppercase Spot pair such as BTCUSDT")
    if interval not in _INTERVALS:
        raise ValueError("unsupported Binance Spot interval")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError("limit must be an integer from 1 to 1000")

    query = urlencode({"symbol": symbol, "interval": interval, "limit": limit})
    with urlopen(f"{_BASE_URL}?{query}", timeout=10) as response:
        rows = json.load(response)
    if not isinstance(rows, list):
        raise ValueError("Binance returned an unexpected response")

    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    candles: list[Candle] = []
    for row in rows:
        try:
            if not isinstance(row, list) or len(row) < 7:
                raise ValueError("expected a kline array with at least seven fields")
            open_ms, close_ms = int(row[0]), int(row[6])
            if close_ms >= now_ms:
                continue
            values = [float(row[index]) for index in range(1, 6)]
            opened, high, low, closed, volume = values
            if any(not math.isfinite(price) or price <= 0 for price in values[:4]):
                raise ValueError("prices must be finite and positive")
            if not math.isfinite(volume) or volume < 0:
                raise ValueError("volume must be finite and nonnegative")
            if high < max(opened, low, closed) or low > min(opened, high, closed):
                raise ValueError("inconsistent OHLC prices")
            timestamp = datetime.fromtimestamp(open_ms / 1000, tz=timezone.utc)
            if candles and timestamp <= candles[-1].timestamp:
                raise ValueError("klines are duplicated or out of order")
            candles.append(Candle(timestamp, opened, high, low, closed, volume))
        except (TypeError, IndexError, OverflowError, ValueError) as error:
            raise ValueError(f"Invalid Binance kline at index {len(candles)}: {error}") from error
    return candles
