"""Chronological multi-asset integration of strategies, orders, and portfolio."""

import math
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from quantengine.data import Candle
from quantengine.event_backtest import HistoricalDataHandler, StrategyHandler
from quantengine.orders import (ExecutionConfig, ExecutionFill,
                                ExecutionSimulator, Order, OrderManager)
from quantengine.portfolio import Portfolio, PortfolioSnapshot
from quantengine.risk import RiskConfig, RiskDecision, RiskManager


@dataclass(frozen=True)
class PortfolioBacktestResult:
    snapshots: list[PortfolioSnapshot]
    orders: list[Order]
    fills: list[ExecutionFill]
    portfolio: Portfolio
    risk_decisions: list[RiskDecision] = field(default_factory=list)
    execution: ExecutionConfig = ExecutionConfig()


def run_portfolio_backtest(
    data: Mapping[str, Iterable[Candle]],
    strategies: Mapping[str, StrategyHandler], *,
    initial_cash: float = 1000.0,
    allocation_fraction: float | None = None,
    execution: ExecutionConfig | None = None,
    risk: RiskConfig | None = None,
    on_progress: Callable[[int, int], None] | None = None,
) -> PortfolioBacktestResult:
    """Run one long/flat strategy per asset with shared cash.

    A close signal submits a market order for a later open. Buy quantity is
    fixed at signal time using a fraction of current cash and that close;
    a later gap may reject it. Sells precede buys, then symbols sort by name.
    Open-time participation uses the *previous completed* bar's volume.
    An optional observer receives completed and total timestamp counts.
    """
    if not data or set(data) != set(strategies):
        raise ValueError("data and strategies must contain the same nonempty symbols")
    if len({id(strategy) for strategy in strategies.values()}) != len(strategies):
        raise ValueError("each symbol requires a separate strategy instance")
    if allocation_fraction is None:
        allocation_fraction = 1 / len(strategies) if risk is None or risk.sizing == "cash" else 1
    if (isinstance(allocation_fraction, bool) or not math.isfinite(allocation_fraction)
            or not 0 < allocation_fraction <= 1):
        raise ValueError("allocation_fraction must be in (0, 1]")
    config = execution or ExecutionConfig()
    simulator = ExecutionSimulator(config)
    portfolio = Portfolio(initial_cash)
    controls = RiskManager(risk or RiskConfig(), initial_cash)
    decisions: list[RiskDecision] = []
    forced_exits: set[str] = set()
    manager = OrderManager()
    fills: list[ExecutionFill] = []
    pending: dict[str, int] = {}
    previous_volume: dict[str, float] = {}
    at_time: dict[datetime, dict[str, tuple[int, Candle]]] = {}

    for symbol, source in data.items():
        if not symbol or not symbol.strip():
            raise ValueError("symbols must be nonempty")
        observations = list(source)
        HistoricalDataHandler(observations)  # Validate before any state changes.
        strategies[symbol].reset()
        for index, candle in enumerate(observations):
            at_time.setdefault(candle.timestamp, {})[symbol] = (index, candle)

    for completed, timestamp in enumerate(sorted(at_time), start=1):
        current = at_time[timestamp]
        opening_marks = portfolio.marks | {s: c.open for s, (_, c) in current.items()}
        opening_equity = portfolio.cash + math.fsum(
            p.quantity * opening_marks[s] for s, p in portfolio.positions.items()
        )
        halt = controls.observe(timestamp, opening_equity, close=False)
        # Process all opens before exposing any completed candle at this time.
        def fill_priority(symbol: str) -> tuple[int, str]:
            order_id = pending.get(symbol)
            is_sell = order_id is not None and manager.orders[order_id].side == "sell"
            return (0 if is_sell else 1, symbol)

        for symbol in sorted(current, key=fill_priority):
            index, candle = current[symbol]
            order_id = pending.get(symbol)
            if order_id is None:
                continue
            order = manager.orders[order_id]
            if order.status not in ("accepted", "partially_filled"):
                pending.pop(symbol)
                continue
            known_volume = previous_volume.get(symbol, 0.0)
            if order.side == "buy" and index >= order.eligible_index:
                reason = halt
                if risk is not None:
                    capacity = controls.capacity(symbol, portfolio, opening_marks, config)
                    attempted = min(order.remaining, known_volume * config.max_participation)
                    if attempted > capacity and not math.isclose(attempted, capacity, rel_tol=1e-12):
                        reason = reason or "entry_limit_at_open"
                if reason:
                    manager.reject(order_id, reason)
                    decisions.append(RiskDecision(timestamp, symbol, reason))
                    pending.pop(symbol)
                    continue
            open_only = Candle(candle.timestamp, candle.open, candle.open,
                               candle.open, candle.open, known_volume)
            held_position = portfolio.positions.get(symbol)
            fill = simulator.process(manager, order_id, open_only, index,
                                     cash=portfolio.cash,
                                     held_units=held_position.quantity
                                     if held_position is not None else 0.0)
            if fill is not None:
                portfolio.apply_fill(fill)
                fills.append(fill)
                # A prior fill's commission and slippage can halt later buys at this open.
                opening_equity -= fill.fee + fill.quantity * abs(fill.price - fill.base_price)
                halt = controls.observe(timestamp, opening_equity, close=False)
                if symbol not in portfolio.positions:
                    forced_exits.discard(symbol)
            if order.status in ("filled", "rejected", "cancelled", "expired"):
                pending.pop(symbol)

        # Only now reveal completed bars, produce signals, and submit orders.
        fresh = {symbol: candle.close for symbol, (_, candle) in current.items()}
        snapshot = portfolio.mark_to_market(timestamp, fresh)
        halt = controls.observe(timestamp, snapshot.equity, close=True)
        if halt:
            for name, order_id in list(pending.items()):
                if manager.orders[order_id].side == "buy":
                    manager.cancel(order_id)
                    pending.pop(name)
                    decisions.append(RiskDecision(timestamp, name, halt))
        for symbol in sorted(current):
            index, candle = current[symbol]
            previous_volume[symbol] = candle.volume
            controls.closes[symbol].append(candle.close)
            signal = strategies[symbol].on_close(candle)
            if signal is not None and (type(signal) is not int or signal not in (0, 1)):
                raise ValueError("strategy signals must be None, 0, or 1")
            position = portfolio.positions.get(symbol)
            if position and symbol not in forced_exits:
                reason = controls.exit_reason(position.average_entry_price, candle.close)
                if reason:
                    forced_exits.add(symbol)
                    decisions.append(RiskDecision(timestamp, symbol, reason))
            if symbol in forced_exits:
                signal = 0
            if signal is None:
                continue
            active_id = pending.get(symbol)
            if active_id is not None:
                active = manager.orders[active_id]
                if (signal == 1 and active.side == "buy") or (
                    signal == 0 and active.side == "sell"
                ):
                    continue
                manager.cancel(active_id)
                pending.pop(symbol)
            held = position.quantity if position is not None else 0.0
            if signal == 1 and held == 0:
                quantity = controls.entry_size(symbol, portfolio, allocation_fraction, config)
                if halt or quantity <= 0:
                    decisions.append(RiskDecision(timestamp, symbol, halt or "no_entry_capacity"))
                    continue
                order = manager.create(symbol, "buy", quantity)
                manager.submit(order.id, index, config.delay_bars)
                pending[symbol] = order.id
            elif signal == 0 and held > 0:
                order = manager.create(symbol, "sell", held)
                manager.submit(order.id, index, config.delay_bars)
                pending[symbol] = order.id

        if on_progress is not None:
            on_progress(completed, len(at_time))

    for order_id in pending.values():
        manager.expire(order_id)  # No later bar exists in this bounded run.

    return PortfolioBacktestResult(portfolio.history, list(manager.orders.values()),
                                   fills, portfolio, decisions, config)
