"""Calculate trade statistics from actual fills and final portfolio marks."""

import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from statistics import fmean

from quantengine.orders import same_quantity
from quantengine.portfolio_backtest import PortfolioBacktestResult


@dataclass(frozen=True)
class TradeMetrics:
    total_trades: int
    wins: int
    losses: int
    breakeven: int
    win_rate: float | None
    loss_rate: float | None
    average_win: float | None
    average_loss: float | None
    largest_win: float | None
    largest_loss: float | None
    gross_profit: float
    gross_loss: float
    profit_factor: float | None
    expectancy: float | None
    average_holding_days: float | None
    max_consecutive_wins: int
    max_consecutive_losses: int
    turnover: float
    commissions: float
    execution_drag: float
    total_transaction_costs: float
    asset_pnl: dict[str, float]


def trade_metrics(run: PortfolioBacktestResult) -> TradeMetrics:
    """One round trip spans first entry through final exit, including partial fills."""
    quantities: dict[str, float] = defaultdict(float)
    opened: dict[str, datetime] = {}
    flows: dict[str, list[float]] = defaultdict(list)
    contributions: dict[str, float] = defaultdict(float)
    profits: list[float] = []
    durations: list[float] = []
    traded = drag = 0.0
    wins_in_row = losses_in_row = max_wins = max_losses = 0
    for fill in run.fills:
        symbol = fill.symbol
        notional = fill.quantity * fill.price
        traded += notional
        drag += fill.quantity * abs(fill.price - fill.base_price)
        if fill.side == "buy":
            opened.setdefault(symbol, fill.timestamp)
            quantities[symbol] += fill.quantity
            flows[symbol].append(-notional - fill.fee)
        else:
            closing = same_quantity(quantities[symbol], fill.quantity)
            quantities[symbol] -= fill.quantity
            flows[symbol].append(notional - fill.fee)
            if closing:
                pnl = math.fsum(flows.pop(symbol))
                quantities[symbol] = 0.0
                if abs(pnl) < 1e-10:
                    pnl = 0.0
                profits.append(pnl)
                contributions[symbol] += pnl
                durations.append((fill.timestamp - opened.pop(symbol)).total_seconds() / 86400)
                wins_in_row = wins_in_row + 1 if pnl > 0 else 0
                losses_in_row = losses_in_row + 1 if pnl < 0 else 0
                max_wins = max(max_wins, wins_in_row)
                max_losses = max(max_losses, losses_in_row)

    for symbol, position in run.portfolio.positions.items():
        contributions[symbol] += math.fsum(flows[symbol]) + position.quantity * run.portfolio.marks[symbol]
    wins = [p for p in profits if p > 0]
    losses = [p for p in profits if p < 0]
    gross_profit, gross_loss = math.fsum(wins), math.fsum(losses)
    count = len(profits)
    fees = run.portfolio.total_fees
    average_equity = fmean(row.equity for row in run.snapshots)
    return TradeMetrics(
        total_trades=count, wins=len(wins), losses=len(losses),
        breakeven=count - len(wins) - len(losses),
        win_rate=len(wins) / count if count else None,
        loss_rate=len(losses) / count if count else None,
        average_win=fmean(wins) if wins else None,
        average_loss=fmean(losses) if losses else None,
        largest_win=max(wins, default=None), largest_loss=min(losses, default=None),
        gross_profit=gross_profit, gross_loss=gross_loss,
        profit_factor=gross_profit / -gross_loss if losses else None,
        expectancy=fmean(profits) if count else None,
        average_holding_days=fmean(durations) if count else None,
        max_consecutive_wins=max_wins, max_consecutive_losses=max_losses,
        turnover=traded / average_equity, commissions=fees, execution_drag=drag,
        total_transaction_costs=fees + drag, asset_pnl=dict(contributions),
    )
