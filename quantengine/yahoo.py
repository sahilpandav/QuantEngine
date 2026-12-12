"""Bounded Yahoo daily equity/ETF candles and corporate-action records."""

import math
from dataclasses import dataclass
from datetime import date, datetime, timezone

import yfinance as yf

from quantengine.data import Candle
from quantengine.dataset import summarize_candles


@dataclass(frozen=True)
class CorporateAction:
    session: date
    dividend: float
    split_ratio: float


@dataclass(frozen=True)
class YahooDailyData:
    candles: list[Candle]
    actions: list[CorporateAction]


def fetch_yahoo_daily(
    symbol: str, start: date, end: date, *, auto_adjust: bool = True,
) -> YahooDailyData:
    """Fetch completed daily bars in [start, end), preserving action events.

    `auto_adjust=True` uses yfinance's dividend/split adjusted OHLC. Volume is
    whatever Yahoo returns; it is not synthetically adjusted here. An action
    record is informational and is never credited to a portfolio by this module.
    """
    _validate_yahoo_request(symbol, start, end, auto_adjust)
    frame = yf.Ticker(symbol).history(
        start=start.isoformat(), end=end.isoformat(), interval="1d",
        auto_adjust=auto_adjust, actions=True, repair=False, keepna=True,
        raise_errors=True,
    )
    if frame.empty:
        return YahooDailyData([], [])
    required = ("Open", "High", "Low", "Close", "Volume")
    if any(column not in frame.columns for column in required):
        raise ValueError("Yahoo response is missing OHLCV columns")
    if frame.index.tz is None:
        raise ValueError("Yahoo daily timestamps must include an exchange timezone")
    candles: list[Candle] = []
    actions: list[CorporateAction] = []
    for timestamp, row in frame.iterrows():
        session = timestamp.date()
        if not start <= session < end:
            raise ValueError("Yahoo returned a session outside the requested range")
        prices = [float(row[column]) for column in required]
        candle = Candle(timestamp.to_pydatetime().astimezone(timezone.utc), *prices)
        candles.append(candle)
        dividend = float(row.get("Dividends", 0.0))
        split_ratio = float(row.get("Stock Splits", 0.0))
        if not math.isfinite(dividend) or dividend < 0:
            raise ValueError("Yahoo returned an invalid dividend")
        if not math.isfinite(split_ratio) or split_ratio < 0:
            raise ValueError("Yahoo returned an invalid split ratio")
        if dividend or split_ratio:
            actions.append(CorporateAction(session, dividend, split_ratio))
    summarize_candles(candles)
    return YahooDailyData(candles, actions)


def _validate_yahoo_request(
    symbol: str, start: date, end: date, auto_adjust: bool,
) -> None:
    if (not symbol or len(symbol) > 32 or not symbol.isascii()
            or any(character not in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.^=-"
                   for character in symbol)):
        raise ValueError("symbol must be an uppercase Yahoo market symbol")
    if (not isinstance(start, date) or isinstance(start, datetime)
            or not isinstance(end, date) or isinstance(end, datetime)
            or start >= end):
        raise ValueError("Yahoo daily start and end must be ordered dates")
    if end > datetime.now(timezone.utc).date():
        raise ValueError("Yahoo daily end must exclude the current session")
    if not isinstance(auto_adjust, bool):
        raise ValueError("auto_adjust must be a boolean")
