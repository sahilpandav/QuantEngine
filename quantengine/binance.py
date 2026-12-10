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
    _validate_request(symbol, interval, limit)
    rows = _fetch_page({"symbol": symbol, "interval": interval, "limit": limit})
    return _parse_rows(rows)


def fetch_binance_history(
    symbol: str, interval: str, start: datetime, end: datetime
) -> list[Candle]:
    """Fetch completed Spot candles with open times in [start, end).

    Both bounds must include a timezone. Requests use pages of at most 1,000
    candles; a safety cap prevents an unexpectedly large download. Missing
    market intervals are left as gaps, not silently filled.
    """
    _validate_request(symbol, interval, 1000)
    if start.tzinfo is None or start.utcoffset() is None:
        raise ValueError("start must include a timezone")
    if end.tzinfo is None or end.utcoffset() is None:
        raise ValueError("end must include a timezone")
    if start >= end:
        raise ValueError("start must be before end")

    cursor_ms = int(start.timestamp() * 1000)
    end_ms = int(end.timestamp() * 1000)
    candles: list[Candle] = []
    for _ in range(100):
        rows = _fetch_page({
            "symbol": symbol,
            "interval": interval,
            "limit": 1000,
            "startTime": cursor_ms,
            "endTime": end_ms - 1,
        })
        if not rows:
            return candles
        page = _parse_rows(rows)
        if candles and page and page[0].timestamp <= candles[-1].timestamp:
            raise ValueError("Binance returned duplicate or out-of-order pages")
        candles.extend(page)
        try:
            next_cursor_ms = int(rows[-1][0]) + 1
        except (IndexError, TypeError, ValueError) as error:
            raise ValueError("Binance returned an invalid page boundary") from error
        if next_cursor_ms <= cursor_ms:
            raise ValueError("Binance page did not advance")
        if next_cursor_ms >= end_ms or len(rows) < 1000:
            return candles
        cursor_ms = next_cursor_ms
    raise ValueError("Download exceeded 100 pages; request a shorter date range")


def _validate_request(symbol: str, interval: str, limit: int) -> None:
    if not symbol.isascii() or not symbol.isalnum() or not symbol.isupper():
        raise ValueError("symbol must be an uppercase Spot pair such as BTCUSDT")
    if interval not in _INTERVALS:
        raise ValueError("unsupported Binance Spot interval")
    if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 1000:
        raise ValueError("limit must be an integer from 1 to 1000")



def _fetch_page(parameters: dict[str, str | int]) -> list:
    query = urlencode(parameters)
    with urlopen(f"{_BASE_URL}?{query}", timeout=10) as response:
        rows = json.load(response)
    if not isinstance(rows, list):
        raise ValueError("Binance returned an unexpected response")
    return rows


def _parse_rows(rows: list) -> list[Candle]:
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
