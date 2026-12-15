"""Bounded, reproducible searches over independent portfolio simulations."""

import math
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from multiprocessing import get_context
from random import Random
from typing import Literal

from .analytics import PerformanceReport, analyze_portfolio
from .benchmarks import buy_and_hold_benchmark
from .data import Candle
from .orders import ExecutionConfig
from .portfolio_backtest import run_portfolio_backtest
from .risk import RiskConfig
from .strategies import create_strategy

type Data = dict[str, list[Candle]]
type Parameters = dict[str, int | float]
type Progress = Callable[[int, int], None]
type Objective = Literal["sharpe", "sortino", "calmar", "cagr", "total_return"]


@dataclass(frozen=True)
class Simulation:
    strategy: str
    initial_cash: float = 1000
    allocation_fraction: float | None = None
    risk: RiskConfig = RiskConfig()
    execution: ExecutionConfig = ExecutionConfig()
    periods_per_year: float = 365
    annual_risk_free_rate: float = 0
    confidence: float = 0.95
    benchmark: Literal["cash", "risk_free", "buy_and_hold"] | None = None


@dataclass(frozen=True)
class Search:
    ranges: dict[str, list[int | float]]
    method: Literal["grid", "random"] = "grid"
    objective: Objective = "sharpe"
    max_trials: int = 32
    seed: int = 42
    workers: int = 1
    min_trades: int = 0
    max_drawdown: float = 1

    def candidates(self, strategy: str, base: Parameters) -> list[Parameters]:
        if self.method not in ("grid", "random") or self.objective not in (
            "sharpe",
            "sortino",
            "calmar",
            "cagr",
            "total_return",
        ):
            raise ValueError("Unknown method or objective")
        if any(
            type(n) is not int
            for n in (self.max_trials, self.workers, self.seed, self.min_trades)
        ) or not (
            1 <= self.max_trials <= 128
            and 1 <= self.workers <= 4
            and 0 <= self.seed < 2**32
            and self.min_trades >= 0
            and type(self.max_drawdown) in (float, int)
            and 0 <= self.max_drawdown <= 1
        ):
            raise ValueError(
                "Check trials (1–128), workers (1–4), seed and constraints"
            )
        fixed = create_strategy(strategy, **base).parameters
        if self.ranges.keys() - fixed.keys():
            raise ValueError("Provide only parameters of the selected strategy")
        names = sorted(self.ranges)
        size = 1
        for name in names:
            values = self.ranges[name]
            if not 1 <= len(values) <= 128 or len(set(values)) != len(values):
                raise ValueError(f"Supply 1–128 distinct values for {name}")
            if any(type(x) not in (int, float) or not abs(x) <= 1e9 for x in values):
                raise ValueError(f"Invalid range for {name}")
            size *= len(values)
        if self.method == "grid" and size > self.max_trials:
            raise ValueError(
                f"Grid has {size} trials. Narrow ranges or choose random search."
            )
        if size > 2**63 - 1:
            raise ValueError("Parameter space is too large")
        indices = range(size)
        if self.method == "random":
            indices = Random(self.seed).sample(indices, min(size, self.max_trials))
        # Decode a Cartesian index without materializing the full product.
        result = []
        for index in indices:
            params = fixed.copy()
            for name in reversed(names):
                index, digit = divmod(index, len(self.ranges[name]))
                params[name] = self.ranges[name][digit]
            result.append(create_strategy(strategy, **params).parameters)
        return result


@dataclass(frozen=True)
class Trial:
    parameters: Parameters
    total_return: float
    max_drawdown: float
    trades: int
    sharpe: float | None
    sortino: float | None
    cagr: float | None
    calmar: float | None
    score: float | None
    excluded: str | None


@dataclass(frozen=True)
class Rankings:
    start: str
    end: str
    trials: list[Trial]


def simulate(data: Data, model: Simulation, params: Parameters) -> PerformanceReport:
    portfolio = run_portfolio_backtest(
        data,
        {s: create_strategy(model.strategy, **params) for s in data},
        initial_cash=model.initial_cash,
        allocation_fraction=model.allocation_fraction,
        risk=model.risk,
        execution=model.execution,
    )
    benchmark = model.benchmark
    if benchmark == "buy_and_hold":
        symbol = next(iter(data))
        benchmark = buy_and_hold_benchmark(portfolio, symbol, data[symbol])
    return analyze_portfolio(
        portfolio,
        periods_per_year=model.periods_per_year,
        annual_risk_free_rate=model.annual_risk_free_rate,
        confidence=model.confidence,
        benchmark=benchmark,
    )


def summarize(report: PerformanceReport, params: Parameters, search: Search) -> Trial:
    score = getattr(report, search.objective)
    if any(
        x is not None and not math.isfinite(x)
        for x in (
            report.total_return,
            report.max_drawdown,
            report.sharpe,
            report.sortino,
            report.cagr,
            report.calmar,
        )
    ):
        raise ValueError("Non-finite statistics. Check data and time horizon.")
    reason = None
    if score is None:
        reason = "Undefined objective"
    elif report.trades.total_trades < search.min_trades:
        reason = "Too few closed trades"
    elif report.max_drawdown > search.max_drawdown:
        reason = "Drawdown exceeds limit"
    return Trial(
        params,
        report.total_return,
        report.max_drawdown,
        report.trades.total_trades,
        report.sharpe,
        report.sortino,
        report.cagr,
        report.calmar,
        score,
        reason,
    )


def _trial(data: Data, model: Simulation, search: Search, params: Parameters) -> Trial:
    return summarize(simulate(data, model, params), params, search)


# Initialized only in a spawned child. Each pool belongs to one training slice.
_worker_inputs: tuple[Data, Simulation, Search] | None = None


def _initialize_worker(data: Data, model: Simulation, search: Search) -> None:
    global _worker_inputs
    _worker_inputs = (data, model, search)


def _worker_trial(params: Parameters) -> Trial:
    if _worker_inputs is None:
        raise RuntimeError("Worker was not initialized")
    return _trial(*_worker_inputs, params)


def optimize(
    data: Data,
    model: Simulation,
    base: Parameters,
    search: Search,
    progress: Progress | None = None,
) -> Rankings:
    candidates = search.candidates(model.strategy, base)
    total = len(candidates)
    if progress:
        progress(0, total)
    trials = []

    def collect(trial: Trial) -> None:
        trials.append(trial)
        if progress:
            progress(len(trials), total)

    if search.workers == 1 or total == 1:
        for params in candidates:
            collect(_trial(data, model, search, params))
    else:
        # Bounded batches keep cancellation from leaving a full grid queued.
        with ProcessPoolExecutor(
            min(search.workers, total),
            mp_context=get_context("spawn"),
            initializer=_initialize_worker,
            initargs=(data, model, search),
        ) as pool:
            for i in range(0, total, search.workers):
                futures = [
                    pool.submit(_worker_trial, p)
                    for p in candidates[i : i + search.workers]
                ]
                for future in futures:
                    collect(future.result())
    trials.sort(
        key=lambda t: (
            t.excluded is not None,
            -(t.score or 0),
            t.max_drawdown,
            sorted(t.parameters.items()),
        )
    )
    return Rankings(
        min(b[0].timestamp for b in data.values()).isoformat(),
        max(b[-1].timestamp for b in data.values()).isoformat(),
        trials,
    )
