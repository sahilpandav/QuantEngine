"""Chronological, single-asset event coordinator for Phase 6."""

import math
from abc import ABC, abstractmethod
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from quantengine.data import Candle
from quantengine.events import FillEvent, MarketEvent, OrderEvent, SignalEvent


class StrategyHandler(ABC):
    """A strategy sees only completed candles, one at a time."""

    def reset(self) -> None:
        """Clear run-specific state before a backtest."""

    @abstractmethod
    def on_close(self, candle: Candle) -> int | None:
        """Return 1 for long, 0 for flat, or None to retain the target."""


class HistoricalDataHandler:
    """Validate and reveal only the current open, then completed candle."""

    def __init__(self, candles: Iterable[Candle]) -> None:
        self._candles = list(candles)
        previous = None
        for candle in self._candles:
            stamp = candle.timestamp
            if stamp.tzinfo is None or stamp.utcoffset() is None:
                raise ValueError("candle timestamps must include a timezone")
            if previous is not None and stamp <= previous:
                raise ValueError("candle timestamps must be strictly increasing")
            prices = (candle.open, candle.high, candle.low, candle.close)
            if any(not math.isfinite(value) or value <= 0 for value in prices):
                raise ValueError("candle prices must be finite and positive")
            if candle.high < max(prices) or candle.low > min(prices):
                raise ValueError("candle high/low bounds are inconsistent")
            if not math.isfinite(candle.volume) or candle.volume < 0:
                raise ValueError("candle volume must be finite and nonnegative")
            previous = stamp

    def __iter__(self) -> Iterator[MarketEvent]:
        for candle in self._candles:
            yield MarketEvent(candle.timestamp, "open", candle.open)
            yield MarketEvent(candle.timestamp, "close", candle.close, candle)


@dataclass(frozen=True)
class EventBacktestResult:
    equity: list[float]
    positions: list[int]
    fills: list[FillEvent]
    events: list[MarketEvent | SignalEvent | OrderEvent | FillEvent]


def run_event_backtest(
    candles: Iterable[Candle], strategy: StrategyHandler, *,
    initial_cash: float = 1000.0, fee_rate: float = 0.0,
) -> EventBacktestResult:
    """Process queued events; a close order can fill only at a later open."""
    if not math.isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be finite and positive")
    if not math.isfinite(fee_rate) or not 0 <= fee_rate < 1:
        raise ValueError("fee_rate must be finite and in [0, 1)")
    handler = HistoricalDataHandler(candles)
    strategy.reset()
    queue: deque[MarketEvent | SignalEvent | OrderEvent | FillEvent] = deque()
    pending: OrderEvent | None = None
    cash = initial_cash
    units = 0.0
    equity: list[float] = []
    positions: list[int] = []
    fills: list[FillEvent] = []
    events: list[MarketEvent | SignalEvent | OrderEvent | FillEvent] = []

    for market in handler:
        queue.append(market)
        while queue:
            event = queue.popleft()
            events.append(event)
            if isinstance(event, MarketEvent):
                if event.stage == "open":
                    if pending is not None and pending.created_at < event.timestamp:
                        if pending.target == 1 and units == 0:
                            bought = cash / (event.price * (1 + fee_rate))
                            fee = bought * event.price * fee_rate
                            units, cash = bought, 0.0
                            queue.append(FillEvent(event.timestamp, "buy", event.price,
                                                   bought, fee))
                        elif pending.target == 0 and units > 0:
                            fee = units * event.price * fee_rate
                            cash = units * event.price - fee
                            queue.append(FillEvent(event.timestamp, "sell", event.price,
                                                   units, fee))
                            units = 0.0
                        pending = None
                else:
                    assert event.candle is not None
                    signal = strategy.on_close(event.candle)
                    if signal is not None:
                        if type(signal) is not int or signal not in (0, 1):
                            raise ValueError("strategy signals must be None, 0, or 1")
                        queue.append(SignalEvent(event.timestamp, signal))
                    equity.append(cash + units * event.price)
                    positions.append(int(units > 0))
            elif isinstance(event, SignalEvent):
                queue.append(OrderEvent(event.timestamp, event.target))
            elif isinstance(event, OrderEvent):
                pending = event
            else:
                fills.append(event)

    return EventBacktestResult(equity, positions, fills, events)
