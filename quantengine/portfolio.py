"""Long-only multi-asset cash, position, and P&L accounting."""

import math
from dataclasses import dataclass, field
from datetime import datetime

from quantengine.orders import ExecutionFill


@dataclass
class Position:
    symbol: str
    quantity: float = 0.0
    average_entry_price: float = 0.0
    cost_basis: float = 0.0  # Includes allocated entry commissions.


@dataclass(frozen=True)
class ClosedPosition:
    symbol: str
    timestamp: datetime
    quantity: float
    average_entry_price: float
    exit_price: float
    realized_pnl: float


@dataclass(frozen=True)
class PortfolioSnapshot:
    timestamp: datetime
    cash: float
    market_value: float
    equity: float
    realized_pnl: float
    unrealized_pnl: float
    exposure: float
    allocations: dict[str, float]
    stale_marks: tuple[str, ...]
    units: dict[str, float] = field(default_factory=dict)


@dataclass
class Portfolio:
    """Book fills, then mark all open positions at known close prices."""

    initial_cash: float
    cash: float = field(init=False)
    positions: dict[str, Position] = field(default_factory=dict)
    closed_positions: list[ClosedPosition] = field(default_factory=list)
    total_fees: float = 0.0
    realized_pnl: float = 0.0
    marks: dict[str, float] = field(default_factory=dict)
    history: list[PortfolioSnapshot] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not math.isfinite(self.initial_cash) or self.initial_cash <= 0:
            raise ValueError("initial_cash must be finite and positive")
        self.cash = float(self.initial_cash)

    def apply_fill(self, fill: ExecutionFill) -> None:
        if (not fill.symbol or not math.isfinite(fill.quantity) or fill.quantity <= 0
                or not math.isfinite(fill.price) or fill.price <= 0
                or not math.isfinite(fill.fee) or fill.fee < 0):
            raise ValueError("fill must have valid symbol, quantity, price, and fee")
        notional = fill.quantity * fill.price
        if fill.side == "buy":
            spent = notional + fill.fee
            if spent > self.cash + 1e-10:
                raise ValueError("insufficient cash for fill")
            position = self.positions.setdefault(fill.symbol, Position(fill.symbol))
            prior_quantity = position.quantity
            position.quantity += fill.quantity
            position.average_entry_price = (
                (prior_quantity * position.average_entry_price + notional)
                / position.quantity
            )
            position.cost_basis += spent
            self.cash = max(0.0, self.cash - spent)
        elif fill.side == "sell":
            position = self.positions.get(fill.symbol)
            if position is None or fill.quantity > position.quantity + 1e-10:
                raise ValueError("insufficient units for fill")
            if fill.fee > notional:
                raise ValueError("sale fee exceeds proceeds")
            allocated_basis = position.cost_basis * fill.quantity / position.quantity
            proceeds = notional - fill.fee
            pnl = proceeds - allocated_basis
            self.cash += proceeds
            self.realized_pnl += pnl
            self.closed_positions.append(ClosedPosition(
                fill.symbol, fill.timestamp, fill.quantity,
                position.average_entry_price, fill.price, pnl,
            ))
            position.quantity -= fill.quantity
            position.cost_basis -= allocated_basis
            if position.quantity <= 1e-12:
                del self.positions[fill.symbol]
        else:
            raise ValueError("fill side must be buy or sell")
        self.total_fees += fill.fee

    def mark_to_market(self, timestamp: datetime,
                       prices: dict[str, float]) -> PortfolioSnapshot:
        if timestamp.tzinfo is None or timestamp.utcoffset() is None:
            raise ValueError("timestamp must include a timezone")
        if self.history and timestamp <= self.history[-1].timestamp:
            raise ValueError("snapshot timestamps must be strictly increasing")
        for symbol, price in prices.items():
            if not math.isfinite(price) or price <= 0:
                raise ValueError("mark prices must be finite and positive")
            self.marks[symbol] = price
        missing = set(self.positions) - set(self.marks)
        if missing:
            raise ValueError(f"missing marks for open positions: {sorted(missing)}")
        stale_marks = tuple(sorted(set(self.positions) - set(prices)))
        values = {symbol: position.quantity * self.marks[symbol]
                  for symbol, position in self.positions.items()}
        market_value = math.fsum(values.values())
        equity = self.cash + market_value
        unrealized = math.fsum(values[symbol] - position.cost_basis
                               for symbol, position in self.positions.items())
        if not math.isclose(self.realized_pnl + unrealized,
                            equity - self.initial_cash, rel_tol=1e-10, abs_tol=1e-8):
            raise AssertionError("portfolio P&L does not reconcile with equity")
        snapshot = PortfolioSnapshot(
            timestamp, self.cash, market_value, equity, self.realized_pnl,
            unrealized, market_value / equity if equity > 0 else 0.0,
            {symbol: value / equity for symbol, value in values.items()}
            if equity > 0 else {}, stale_marks,
            {s: p.quantity for s, p in self.positions.items()},
        )
        self.history.append(snapshot)
        return snapshot

    @property
    def equity(self) -> float:
        return self.history[-1].equity if self.history else self.cash
