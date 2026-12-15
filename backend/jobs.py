"""Bounded single-process job queue for a local research session."""

import hashlib
import logging
import time
from concurrent.futures import CancelledError, ThreadPoolExecutor
from datetime import UTC, datetime
from importlib.metadata import version
from pathlib import Path
from threading import Event, Lock
from uuid import uuid4

from fastapi import HTTPException

from quantengine import strategies
from quantengine.analytics import analyze_portfolio, benchmark_curve
from quantengine.benchmarks import buy_and_hold_benchmark
from quantengine.data import Candle
from quantengine.optimization import Rankings, Simulation, optimize
from quantengine.portfolio_analysis import diversification
from quantengine.portfolio_backtest import run_portfolio_backtest

from quantengine.validation import Validation, validate
from .schemas import (
    PlanInput,
    Config,
    Dataset,
    Report,
    Result,
    Run,
    SearchInput,
    StudyReport,
)

log = logging.getLogger("uvicorn.error")
TERMINAL = {"completed", "cancelled", "failed"}
STRATEGY_VERSION = hashlib.sha256(Path(strategies.__file__).read_bytes()).hexdigest()


class Jobs:
    def __init__(self, capacity: int, max_active: int, timeout: int):
        self.capacity = capacity
        self.max_active = max_active
        self.timeout = timeout
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="research")
        self.lock = Lock()
        self.runs: dict[str, Run] = {}
        self.results: dict[str, Result | Rankings | Validation] = {}
        self.stops: dict[str, Event] = {}

    def close(self) -> None:
        with self.lock:
            for stop in self.stops.values():
                stop.set()
        self.pool.shutdown(wait=True)

    def submit(
        self,
        config: Config,
        sources: list[Dataset],
        data: dict[str, list[Candle]],
        search: SearchInput | None = None,
        plan: PlanInput | None = None,
    ) -> Run:
        run = Run(
            id=uuid4().hex,
            created=datetime.now(UTC),
            config=config,
            search=search,
            plan=plan,
            datasets=sources,
            engine_version=version("quantengine"),
            strategy_version=STRATEGY_VERSION,
        )
        with self.lock:
            if len(self.stops) >= self.max_active:
                raise HTTPException(
                    429, "Job queue full. Try again after another run finishes."
                )
            if len(self.runs) >= self.capacity:
                oldest = next((k for k in self.runs if k not in self.stops), None)
                if oldest is None:
                    raise HTTPException(429, "All job slots are busy")
                del self.runs[oldest]
                self.results.pop(oldest, None)
            stop = self.stops[run.id] = Event()
            self.runs[run.id] = run
            self.pool.submit(self._work, run, data, stop)
            return run.model_copy()

    def history(self) -> list[Run]:
        with self.lock:
            return [
                r.model_copy() for r in reversed(self.runs.values()) if r.search is None
            ]

    def _lookup(self, key: str) -> Run:
        if key not in self.runs:
            raise HTTPException(404, "Unknown or expired run")
        return self.runs[key]

    def status(
        self,
        key: str,
        *,
        cancel: bool = False,
        study: bool = False,
        validation: bool = False,
    ) -> Run:
        with self.lock:
            run = self._lookup(key)
            if study != (run.search is not None) or validation != (
                run.plan is not None
            ):
                raise HTTPException(404, "Unknown run type")
            if cancel and run.status not in TERMINAL:
                self.stops[key].set()
                run.status = "cancelled"
            return run.model_copy()

    def report(self, key: str) -> Report:
        with self.lock:
            run = self._lookup(key)
            if key not in self.results:
                raise HTTPException(409, run.error or f"Run is {run.status}")
            result = self.results[key]
            if not isinstance(result, Result):
                raise HTTPException(404, "Unknown backtest")
            return Report(run=run.model_copy(), result=result)

    def study_report(self, key: str, *, validation: bool = False) -> StudyReport:
        with self.lock:
            run = self._lookup(key)
            result = self.results.get(key)
            if not run.search or validation != (run.plan is not None):
                raise HTTPException(404, "Unknown study")
            if result is None:
                raise HTTPException(409, run.error or f"Run is {run.status}")
            return StudyReport(run=run.model_copy(), result=result)

    def _work(self, run: Run, data: dict[str, list[Candle]], stop: Event) -> None:
        deadline = time.monotonic() + self.timeout

        def check() -> None:
            if stop.is_set():
                raise CancelledError
            if time.monotonic() >= deadline:
                raise TimeoutError("Run exceeded its time limit. Select fewer bars.")

        def progress(done: int, total: int) -> None:
            with self.lock:
                check()
                run.completed, run.total = done, total
                run.status = "analyzing" if done == total else "running"

        result = error = None
        try:
            progress(0, len({c.timestamp for bars in data.values() for c in bars}))
            cfg = run.config
            if run.search:
                model = Simulation(
                    **{k: getattr(cfg, k) for k in Simulation.__dataclass_fields__}
                )
                search = run.search.engine()
                if run.plan:
                    result = validate(
                        data, model, cfg.parameters, search, run.plan.engine(), progress
                    )
                else:
                    result = optimize(data, model, cfg.parameters, search, progress)
                check()
                return
            portfolio = run_portfolio_backtest(
                data,
                {
                    s: strategies.create_strategy(cfg.strategy, **cfg.parameters)
                    for s in data
                },
                initial_cash=cfg.initial_cash,
                allocation_fraction=cfg.allocation_fraction,
                risk=cfg.risk,
                execution=cfg.execution,
                on_progress=progress,
            )
            benchmark = cfg.benchmark
            if benchmark == "buy_and_hold":
                symbol = next(iter(data))
                benchmark = buy_and_hold_benchmark(portfolio, symbol, data[symbol])
            check()
            metrics = analyze_portfolio(
                portfolio,
                periods_per_year=cfg.periods_per_year,
                benchmark=benchmark,
                annual_risk_free_rate=cfg.annual_risk_free_rate,
                confidence=cfg.confidence,
            )
            metrics.to_json()  # Fail the job if an extreme input overflowed a statistic.
            result = Result(
                diversification=diversification(data, portfolio.snapshots[-1]),
                strategy_description=next(
                    item.description
                    for item in strategies.list_strategies()
                    if item.name == cfg.strategy
                ),
                metrics=metrics,
                candles=data,
                equity=portfolio.snapshots,
                fills=portfolio.fills,
                orders=portfolio.orders,
                decisions=portfolio.risk_decisions,
                sales=portfolio.portfolio.closed_positions,
                benchmark_equity=benchmark_curve(cfg.initial_cash, metrics),
            )
            check()
        except CancelledError:
            result = None
        except (ValueError, TimeoutError) as exc:
            error = str(exc)
        except Exception:
            log.exception("research_error run_id=%s", run.id)
            error = "Calculation failed. Check input magnitudes and configuration."
        finally:
            with self.lock:
                del self.stops[run.id]
                if stop.is_set():
                    run.status = "cancelled"
                elif error or result is None:
                    run.status, run.error = "failed", error or "Calculation failed"
                else:
                    self.results[run.id] = result
                    run.status = "completed"
                    if isinstance(result, Result):
                        run.total_return = result.metrics.total_return
                log.info("research_finished run_id=%s status=%s", run.id, run.status)
