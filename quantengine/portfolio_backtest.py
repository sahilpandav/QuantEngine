"""Chronological multi-asset integration of strategies, orders, and portfolio."""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from quantengine.data import Candle
from quantengine.event_backtest import HistoricalDataHandler, StrategyHandler
from quantengine.orders import (ExecutionConfig, ExecutionFill,
                                ExecutionSimulator, Order, OrderManager)
from quantengine.portfolio import Portfolio, PortfolioSnapshot


@dataclass(frozen=True)
class PortfolioBacktestResult:
    snapshots: list[PortfolioSnapshot]
    orders: list[Order]
    fills: list[ExecutionFill]
    portfolio: Portfolio


def run_portfolio_backtest(
    data: Mapping[str, Iterable[Candle]],
    strategies: Mapping[str, StrategyHandler], *,
    initial_cash: float = 1000.0,
    allocation_fraction: float | None = None,
    execution: ExecutionConfig | None = None,
) -> PortfolioBacktestResult:
    """Run one long/flat strategy per asset with shared cash.

    A close signal submits a market order for a later open. Buy quantity is
    fixed at signal time using a fraction of current cash and that close;
    a later gap may reject it. Sells precede buys, then symbols sort by name.
    Open-time participation uses the *previous completed* bar's volume.
    """
    if not data or set(data) != set(strategies):
        raise ValueError("data and strategies must contain the same nonempty symbols")
    if allocation_fraction is None:
        allocation_fraction = 1 / len(strategies)
    if not math.isfinite(allocation_fraction) or not 0 < allocation_fraction <= 1:
        raise ValueError("allocation_fraction must be in (0, 1]")
    config = execution or ExecutionConfig()
    simulator = ExecutionSimulator(config)
    portfolio = Portfolio(initial_cash)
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

    for timestamp in sorted(at_time):
        current = at_time[timestamp]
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
            if order.status in ("filled", "rejected", "cancelled", "expired"):
                pending.pop(symbol)

        # Only now reveal completed bars, produce signals, and submit orders.
        for symbol in sorted(current):
            index, candle = current[symbol]
            previous_volume[symbol] = candle.volume
            signal = strategies[symbol].on_close(candle)
            if signal is None:
                continue
            if type(signal) is not int or signal not in (0, 1):
                raise ValueError("strategy signals must be None, 0, or 1")
            active_id = pending.get(symbol)
            if active_id is not None:
                active = manager.orders[active_id]
                if (signal == 1 and active.side == "buy") or (
                    signal == 0 and active.side == "sell"
                ):
                    continue
                manager.cancel(active_id)
                pending.pop(symbol)
            position = portfolio.positions.get(symbol)
            held = position.quantity if position is not None else 0.0
            if signal == 1 and held == 0:
                budget = portfolio.cash * allocation_fraction
                estimated_unit_cost = (
                    candle.close * (1 + config.slippage_rate + config.spread_rate / 2)
                    + config.fixed_slippage
                ) * (1 + config.commission_rate)
                quantity = (budget - config.fixed_commission) / estimated_unit_cost
                if quantity > 0:
                    order = manager.create(symbol, "buy", quantity)
                    manager.submit(order.id, index, config.delay_bars)
                    pending[symbol] = order.id
            elif signal == 0 and held > 0:
                order = manager.create(symbol, "sell", held)
                manager.submit(order.id, index, config.delay_bars)
                pending[symbol] = order.id

        fresh = {symbol: candle.close for symbol, (_, candle) in current.items()}
        portfolio.mark_to_market(timestamp, fresh)

    for order_id in pending.values():
        manager.expire(order_id)  # No later bar exists in this bounded run.

    return PortfolioBacktestResult(portfolio.history, list(manager.orders.values()),
                                   fills, portfolio)
