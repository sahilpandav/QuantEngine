"""Immutable messages passed between the historical backtest components."""

from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from quantengine.data import Candle


@dataclass(frozen=True)
class MarketEvent:
    timestamp: datetime
    stage: Literal["open", "close"]
    price: float
    candle: Candle | None = None


@dataclass(frozen=True)
class SignalEvent:
    timestamp: datetime
    target: Literal[0, 1]


@dataclass(frozen=True)
class OrderEvent:
    created_at: datetime
    target: Literal[0, 1]


@dataclass(frozen=True)
class FillEvent:
    timestamp: datetime
    side: Literal["buy", "sell"]
    price: float
    units: float
    fee: float
