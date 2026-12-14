"""Timestamp-aligned comparison returns for research portfolios."""

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime

from quantengine.data import Candle
from quantengine.portfolio_backtest import PortfolioBacktestResult, run_portfolio_backtest
from quantengine.strategies import BuyAndHold


@dataclass(frozen=True)
class Benchmark:
    """Simple returns keyed by interval end. The first mark establishes the base."""

    name: str
    start: datetime
    returns: Mapping[datetime, float]

    @classmethod
    def from_run(cls, name: str, run: PortfolioBacktestResult) -> "Benchmark":
        rows = run.snapshots
        if not rows:
            raise ValueError("benchmark requires an initial mark")
        returns = {}
        for previous, current in zip(rows, rows[1:]):
            if previous.equity <= 0:
                raise ValueError("benchmark return undefined after zero equity")
            returns[current.timestamp] = current.equity / previous.equity - 1
        return cls(name, rows[0].timestamp, returns)

    def aligned(self, stamps: list[datetime]) -> list[float]:
        if self.start != stamps[0] or set(self.returns) != set(stamps[1:]):
            raise ValueError("benchmark must cover exactly the same start and interval ends")
        values = [self.returns[t] for t in stamps[1:]]
        if any(isinstance(x, bool) or not math.isfinite(x) or x < -1 for x in values):
            raise ValueError("benchmark returns must be finite and at least -100%")
        return values


def buy_and_hold_benchmark(run: PortfolioBacktestResult, symbol: str,
                           candles: Iterable[Candle]) -> Benchmark:
    """Run a selected asset or ETF with matching cash, costs and execution policy."""
    if not run.snapshots:
        raise ValueError("benchmark comparison requires an initial strategy mark")
    reference = run_portfolio_backtest(
        {symbol: candles}, {symbol: BuyAndHold()}, initial_cash=run.portfolio.initial_cash,
        execution=run.execution,
    )
    if not reference.orders or reference.orders[0].status != "filled":
        raise ValueError("buy-and-hold entry did not fully execute; inspect price gaps and liquidity")
    benchmark = Benchmark.from_run(symbol, reference)
    benchmark.aligned([s.timestamp for s in run.snapshots])
    return benchmark
