"""Explicit order state and conservative OHLCV execution assumptions."""

import math
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from quantengine.data import Candle

OrderSide = Literal["buy", "sell"]
OrderKind = Literal["market", "limit", "stop", "stop_loss", "take_profit"]
OrderStatus = Literal["created", "submitted", "accepted", "partially_filled",
                      "filled", "cancelled", "rejected", "expired"]


def _finite_number(value: float) -> bool:
    return not isinstance(value, bool) and math.isfinite(value)


def same_quantity(left: float, right: float) -> bool:
    """Allow float roundoff such as 0.1 + 0.2 vs 0.3 without a minimum lot size."""
    return math.isclose(left, right, rel_tol=1e-15)


@dataclass
class Order:
    id: int
    symbol: str
    side: OrderSide
    quantity: float
    kind: OrderKind
    limit_price: float | None = None
    stop_price: float | None = None
    status: OrderStatus = "created"
    filled_quantity: float = 0.0
    eligible_index: int | None = None
    history: list[OrderStatus] = field(default_factory=lambda: ["created"])
    rejection_reason: str | None = None

    @property
    def remaining(self) -> float:
        return max(0.0, self.quantity - self.filled_quantity)

    def matches_remaining(self, units: float) -> bool:
        """Bound cumulative roundoff in units of the original order's precision."""
        # Each partial fill adds one history entry and one rounded addition.
        tolerance = len(self.history) * math.ulp(self.quantity)
        return units > 0 and math.isclose(units, self.remaining, rel_tol=0, abs_tol=tolerance)


@dataclass(frozen=True)
class ExecutionConfig:
    commission_rate: float = 0.0
    fixed_commission: float = 0.0
    slippage_rate: float = 0.0
    fixed_slippage: float = 0.0
    spread_rate: float = 0.0
    delay_bars: int = 0
    max_participation: float = 1.0
    impact_rate: float = 0.0

    def buy_price(self, base: float, participation: float | None = None) -> float:
        """Budget at maximum impact until the executable quantity is known."""
        fraction = self.max_participation if participation is None else participation
        impact = self.impact_rate * math.sqrt(fraction)
        return base * (1 + self.slippage_rate + self.spread_rate / 2 + impact) + self.fixed_slippage

    def __post_init__(self) -> None:
        for name in ("commission_rate", "fixed_commission", "slippage_rate",
                     "fixed_slippage", "spread_rate", "impact_rate"):
            value = getattr(self, name)
            if not math.isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if not 0 < self.max_participation <= 1:
            raise ValueError("max_participation must be in (0, 1]")
        worst = self.impact_rate * math.sqrt(self.max_participation)
        if self.commission_rate >= 1 or self.slippage_rate + self.spread_rate / 2 + worst >= 1:
            raise ValueError("percentage costs must leave a positive fill price")
        if type(self.delay_bars) is not int or self.delay_bars < 0:
            raise ValueError("delay_bars must be a nonnegative integer")


@dataclass(frozen=True)
class ExecutionFill:
    order_id: int
    symbol: str
    timestamp: datetime
    side: OrderSide
    quantity: float
    base_price: float
    price: float
    fee: float

    def validate(self) -> None:
        """Check the same fill economics before updating orders or holdings."""
        if not self.symbol or not self.symbol.strip() or self.side not in ("buy", "sell"):
            raise ValueError("invalid fill symbol or side")
        for value in (self.quantity, self.base_price, self.price):
            if not _finite_number(value) or value <= 0:
                raise ValueError("fill quantity and prices must be finite and positive")
        if not _finite_number(self.fee) or self.fee < 0:
            raise ValueError("fill fee must be finite and nonnegative")


class OrderManager:
    """Own orders and enforce their lifecycle transitions."""

    def __init__(self) -> None:
        self.orders: dict[int, Order] = {}
        self._next_id = 1

    def create(self, symbol: str, side: OrderSide, quantity: float,
               kind: OrderKind = "market", *, limit_price: float | None = None,
               stop_price: float | None = None) -> Order:
        if not symbol or not symbol.strip():
            raise ValueError("symbol must be nonempty")
        if side not in ("buy", "sell"):
            raise ValueError("side must be buy or sell")
        if kind not in ("market", "limit", "stop", "stop_loss", "take_profit"):
            raise ValueError("unsupported order kind")
        if not _finite_number(quantity) or quantity <= 0:
            raise ValueError("quantity must be finite and positive")
        if kind in ("stop_loss", "take_profit") and side != "sell":
            raise ValueError("protective orders must sell a long position")
        if kind in ("limit", "take_profit"):
            if limit_price is None or not math.isfinite(limit_price) or limit_price <= 0:
                raise ValueError("a positive finite limit_price is required")
        elif limit_price is not None:
            raise ValueError("limit_price is only valid for limit/take_profit orders")
        if kind in ("stop", "stop_loss"):
            if stop_price is None or not math.isfinite(stop_price) or stop_price <= 0:
                raise ValueError("a positive finite stop_price is required")
        elif stop_price is not None:
            raise ValueError("stop_price is only valid for stop/stop_loss orders")
        order = Order(self._next_id, symbol, side, quantity, kind, limit_price, stop_price)
        self.orders[order.id] = order
        self._next_id += 1
        return order

    def submit(self, order_id: int, current_index: int, delay_bars: int = 0) -> Order:
        order = self.orders[order_id]
        if order.status != "created":
            raise ValueError("only created orders can be submitted")
        if type(current_index) is not int or current_index < 0:
            raise ValueError("current_index must be a nonnegative integer")
        if type(delay_bars) is not int or delay_bars < 0:
            raise ValueError("delay_bars must be a nonnegative integer")
        order.eligible_index = current_index + 1 + delay_bars
        self._transition(order, "submitted")
        self._transition(order, "accepted")
        return order

    def cancel(self, order_id: int) -> None:
        order = self.orders[order_id]
        if order.status not in ("submitted", "accepted", "partially_filled"):
            raise ValueError("order cannot be cancelled in its current state")
        self._transition(order, "cancelled")

    def expire(self, order_id: int) -> None:
        order = self.orders[order_id]
        if order.status not in ("submitted", "accepted", "partially_filled"):
            raise ValueError("order cannot expire in its current state")
        self._transition(order, "expired")

    def reject(self, order_id: int, reason: str) -> None:
        order = self.orders[order_id]
        if order.status not in ("submitted", "accepted", "partially_filled"):
            raise ValueError("order cannot be rejected in its current state")
        order.rejection_reason = reason
        self._transition(order, "rejected")

    def record_fill(self, fill: ExecutionFill) -> None:
        order = self.orders[fill.order_id]
        if order.status not in ("accepted", "partially_filled"):
            raise ValueError("order is not active")
        fill.validate()
        if (fill.symbol, fill.side) != (order.symbol, order.side):
            raise ValueError("fill symbol and side must match the order")
        filled = order.filled_quantity + fill.quantity
        complete = order.matches_remaining(fill.quantity)
        if fill.quantity > order.remaining and not complete:
            raise ValueError("fill quantity exceeds remaining order")
        order.filled_quantity = order.quantity if complete else filled
        self._transition(order, "filled" if complete else "partially_filled")

    @staticmethod
    def _transition(order: Order, status: OrderStatus) -> None:
        order.status = status
        order.history.append(status)


class ExecutionSimulator:
    """Fill one active order against a completed OHLCV bar.

    An eligible market order fills at open. Limit/stop orders fill at open if
    crossed by a gap; otherwise a high/low touch fills at the threshold. This
    assumes liquidity at that price and cannot establish intrabar sequencing.
    """

    def __init__(self, config: ExecutionConfig | None = None) -> None:
        self.config = config or ExecutionConfig()

    def process(self, manager: OrderManager, order_id: int, candle: Candle,
                bar_index: int, *, cash: float, held_units: float,
                available_volume: float | None = None) -> ExecutionFill | None:
        order = manager.orders[order_id]
        if order.status not in ("accepted", "partially_filled"):
            return None
        if order.eligible_index is None or bar_index < order.eligible_index:
            return None
        if not math.isfinite(cash) or cash < 0 or not math.isfinite(held_units) or held_units < 0:
            raise ValueError("cash and held_units must be finite and nonnegative")
        if not math.isfinite(candle.volume) or candle.volume < 0:
            raise ValueError("candle volume must be finite and nonnegative")
        if available_volume is not None and (not math.isfinite(available_volume)
                                              or available_volume < 0):
            raise ValueError("available_volume must be finite and nonnegative")
        base = self._base_price(order, candle)
        if base is None:
            return None
        volume = candle.volume if available_volume is None else min(candle.volume,
                                                                     available_volume)
        quantity = min(order.remaining, volume * self.config.max_participation)
        if quantity <= 0:
            return None
        # The order sums fills while the ledger subtracts them. Reconcile the
        # final sale before pricing so the last few rounding bits cannot leave
        # a phantom position or cause an insufficient-units rejection.
        if (order.side == "sell" and order.status == "partially_filled"
                and order.matches_remaining(quantity) and order.matches_remaining(held_units)):
            quantity = held_units
        participation = min(quantity / volume, self.config.max_participation)
        adverse = self.config.slippage_rate + self.config.spread_rate / 2
        adverse += self.config.impact_rate * math.sqrt(participation)
        price = (self.config.buy_price(base, participation)
                 if order.side == "buy" else
                 base * (1 - adverse) - self.config.fixed_slippage)
        if order.kind in ("limit", "take_profit") and (
            (order.side == "buy" and price > order.limit_price)
            or (order.side == "sell" and price < order.limit_price)
        ):
            return None  # Adverse execution cannot violate the limit price.
        if not math.isfinite(price) or price <= 0:
            manager.reject(order_id, "nonpositive simulated fill price")
            return None
        fee = quantity * price * self.config.commission_rate + self.config.fixed_commission
        if order.side == "buy" and quantity * price + fee > cash + 1e-10:
            manager.reject(order_id, "insufficient cash")
            return None
        if (order.side == "sell" and quantity > held_units
                and not same_quantity(quantity, held_units)):
            manager.reject(order_id, "insufficient units")
            return None
        if order.side == "sell" and fee > quantity * price:
            manager.reject(order_id, "fees exceed sale proceeds")
            return None
        fill = ExecutionFill(order.id, order.symbol, candle.timestamp, order.side,
                             quantity, base, price, fee)
        manager.record_fill(fill)
        return fill

    @staticmethod
    def _base_price(order: Order, candle: Candle) -> float | None:
        if order.kind == "market":
            return candle.open
        if order.kind in ("limit", "take_profit"):
            assert order.limit_price is not None
            if order.side == "buy":
                return candle.open if candle.open <= order.limit_price else (
                    order.limit_price if candle.low <= order.limit_price else None)
            return candle.open if candle.open >= order.limit_price else (
                order.limit_price if candle.high >= order.limit_price else None)
        assert order.stop_price is not None
        if order.side == "buy":
            return candle.open if candle.open >= order.stop_price else (
                order.stop_price if candle.high >= order.stop_price else None)
        return candle.open if candle.open <= order.stop_price else (
            order.stop_price if candle.low <= order.stop_price else None)
