"""Long-only sizing and admission rules for shared-cash portfolios."""

import math
from collections import defaultdict, deque
from dataclasses import dataclass
from datetime import date, datetime, timezone
from statistics import stdev
from typing import Literal

from quantengine.orders import ExecutionConfig
from quantengine.portfolio import Portfolio


@dataclass(frozen=True)
class RiskConfig:
    """Fractions are decimals. Volatility is per observed return interval."""

    sizing: Literal["cash", "fixed", "risk", "volatility"] = "cash"
    fixed_units: float | None = None
    risk_per_trade: float | None = None
    volatility_target: float | None = None
    volatility_window: int = 20
    max_position_fraction: float = 1.0
    max_exposure: float = 1.0
    max_positions: int | None = None
    stop_loss: float | None = None
    take_profit: float | None = None
    max_drawdown: float | None = None
    daily_loss_limit: float | None = None

    def __post_init__(self) -> None:
        required = {"cash": None, "fixed": "fixed_units", "risk": "risk_per_trade",
                    "volatility": "volatility_target"}
        if self.sizing not in required:
            raise ValueError("unknown sizing method")
        for name in ("fixed_units", "risk_per_trade", "volatility_target"):
            if (getattr(self, name) is not None) != (required[self.sizing] == name):
                raise ValueError(f"{name} must be supplied exactly for its sizing method")
        if self.sizing == "risk" and self.stop_loss is None:
            raise ValueError("risk sizing requires stop_loss")
        for name in ("max_positions", "volatility_window"):
            value = getattr(self, name)
            if name == "max_positions" and value is None:
                continue
            if type(value) is not int or value < (2 if name == "volatility_window" else 1):
                raise ValueError(f"invalid {name}")
        for name in ("fixed_units", "volatility_target", "risk_per_trade",
                     "max_position_fraction", "max_exposure", "stop_loss",
                     "take_profit", "max_drawdown", "daily_loss_limit"):
            value = getattr(self, name)
            if value is None and name not in ("max_position_fraction", "max_exposure"):
                continue
            if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                raise ValueError(f"{name} must be positive and finite")
            if name not in ("fixed_units", "take_profit", "volatility_target") and value > 1:
                raise ValueError(f"{name} cannot exceed one")
            if name == "stop_loss" and value == 1:
                raise ValueError("stop_loss must be below one")


@dataclass(frozen=True)
class RiskDecision:
    timestamp: datetime
    symbol: str
    reason: str


class RiskManager:
    """Run-local state. All prices supplied to a check must already be known."""

    def __init__(self, config: RiskConfig, initial_cash: float) -> None:
        self.config = config
        self.peak = self.previous_close = self.day_start = initial_cash
        self.day: date | None = None
        self.daily_halt = False
        self.closes: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=config.volatility_window + 1)
        )

    def observe(self, timestamp: datetime, equity: float, *, close: bool) -> str | None:
        """Use the previous UTC day's last close as today's loss reference."""
        day = timestamp.astimezone(timezone.utc).date()
        if day != self.day:
            self.day, self.day_start, self.daily_halt = day, self.previous_close, False
        if close:
            self.peak = max(self.peak, equity)
            self.previous_close = equity
        daily = self.config.daily_loss_limit
        if daily is not None and equity <= self.day_start * (1 - daily):
            self.daily_halt = True
        if self.daily_halt:
            return "daily_loss_limit"
        drawdown = self.config.max_drawdown
        if drawdown is not None and equity <= self.peak * (1 - drawdown):
            return "max_drawdown"
        return None

    def exit_reason(self, entry_price: float, close: float) -> str | None:
        stop, target = self.config.stop_loss, self.config.take_profit
        change = (close - entry_price) / entry_price
        if stop is not None and (change <= -stop or math.isclose(change, -stop, rel_tol=1e-12)):
            return "stop_loss"
        if target is not None and (change >= target or math.isclose(change, target, rel_tol=1e-12)):
            return "take_profit"
        return None

    def entry_size(self, symbol: str, portfolio: Portfolio, allocation: float,
                   costs: ExecutionConfig) -> float:
        """Apply sizing and cash budget at the signal close, before the next open."""
        price = portfolio.marks[symbol]
        unit_cost = costs.buy_price(price) * (1 + costs.commission_rate)
        affordable = (portfolio.cash * allocation - costs.fixed_commission) / unit_cost
        config = self.config
        if config.sizing == "fixed":
            desired = config.fixed_units
        elif config.sizing == "risk":
            desired = portfolio.equity * config.risk_per_trade / (unit_cost * config.stop_loss)
        elif config.sizing == "volatility":
            prices = self.closes[symbol]
            if len(prices) <= config.volatility_window:
                return 0.0
            sigma = stdev(b / a - 1 for a, b in zip(prices, list(prices)[1:]))
            if sigma == 0:
                return 0.0
            desired = portfolio.equity * config.volatility_target / (sigma * price)
        else:
            desired = affordable
        limit = self.capacity(symbol, portfolio, portfolio.marks, costs)
        return max(0.0, min(desired, affordable, limit))

    def capacity(self, symbol: str, portfolio: Portfolio, marks: dict[str, float],
                 costs: ExecutionConfig) -> float:
        """Maximum additional units respecting weights after trading friction."""
        config = self.config
        held = portfolio.positions
        if (config.max_positions is not None and symbol not in held
                and len(held) >= config.max_positions):
            return 0.0
        values = {s: p.quantity * marks[s] for s, p in held.items()}
        invested = math.fsum(values.values())
        equity = portfolio.cash + invested
        price = marks[symbol]
        friction = costs.buy_price(price) * (1 + costs.commission_rate) - price

        def room(weight: float, existing: float) -> float:
            # existing + q*price <= weight*(equity - fixed_fee - q*friction)
            return (weight * (equity - costs.fixed_commission) - existing) / (
                price + weight * friction
            )

        limits = [room(config.max_position_fraction, values.get(symbol, 0.0)),
                  room(config.max_exposure, invested)]
        if config.sizing == "risk":
            budget = equity * config.risk_per_trade / config.stop_loss
            basis = held[symbol].cost_basis if symbol in held else 0.0
            limits.append((budget - basis - costs.fixed_commission) / (price + friction))
        return max(0.0, min(limits))
