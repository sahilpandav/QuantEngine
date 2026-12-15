"""Chronological model selection and conditional, held-out path diagnostics."""

from dataclasses import dataclass, replace
from statistics import fmean
from typing import Literal

import numpy as np

from .optimization import (
    Data,
    Simulation,
    Search,
    Parameters,
    Progress,
    Trial,
    optimize,
    simulate,
    summarize,
)


@dataclass(frozen=True)
class Plan:
    mode: Literal["holdout", "rolling", "expanding"] = "rolling"
    train_bars: int = 90
    test_bars: int = 45
    samples: int = 500
    block: int = 5
    fee_bps: float = 10
    slip_bps: float = 10

    def windows(self, size: int, trials: int) -> list[tuple[int, int, int]]:
        if self.mode not in ("rolling", "expanding", "holdout"):
            raise ValueError("Unknown validation mode")
        if any(
            type(v) is not int
            for v in (self.train_bars, self.test_bars, self.samples, self.block)
        ) or not (
            2 <= self.train_bars <= size - 2
            and 2 <= self.test_bars
            and (self.mode == "holdout" or self.test_bars <= size)
            and 20 <= self.samples <= 2000
            and 1 <= self.block <= 500
            and all(
                type(v) in (int, float) and 0 <= v <= 1000
                for v in (self.fee_bps, self.slip_bps)
            )
        ):
            raise ValueError("Check split lengths, bootstrap settings or stress costs")
        step = size - self.train_bars if self.mode == "holdout" else self.test_bars
        count = (size - self.train_bars) // step
        if not count or self.block >= step:
            raise ValueError("Need a full test window with more bars than block length")
        if count > 20 or count * trials > 128 or size * self.samples > 10_000_000:
            raise ValueError(
                "Limit validation to 20 windows, 128 total training trials and 10M sampled bars"
            )
        return [
            (end - self.train_bars if self.mode == "rolling" else 0, end, end + step)
            for end in range(self.train_bars, size - step + 1, step)
        ]


@dataclass(frozen=True)
class Fold:
    start: str
    split: str
    end: str
    train: Trial
    test: Trial
    stressed: dict[str, float]


@dataclass(frozen=True)
class Distribution:
    p05: float
    median: float
    p95: float
    loss_frequency: float
    counts: list[int]
    edges: list[float]


@dataclass(frozen=True)
class Validation:
    folds: list[Fold]
    equity: dict[str, float]
    linked_return: float
    profitable_fraction: float
    changes: int
    unused_bars: int
    distribution: Distribution
    regime_means: dict[str, float | None]
    stress_returns: dict[str, float]


def bootstrap(
    returns: list[float], samples: int, block: int, seed: int
) -> Distribution:
    """Circular moving blocks with replacement. Limit temporary arrays to 64 paths."""
    n = len(returns)
    if not 1 <= block <= n or not 20 <= samples <= 2000 or n * samples > 10_000_000:
        raise ValueError("Invalid bootstrap dimensions")
    factors = 1 + np.asarray(returns, dtype=float)
    if not np.isfinite(factors).all() or (factors < 0).any():
        raise ValueError("Invalid bootstrap returns")
    rng = np.random.default_rng(seed)
    terminal = np.empty(samples)
    for i in range(0, samples, 64):
        m = min(64, samples - i)
        starts = rng.integers(n, size=(m, (n + block - 1) // block))
        indices = (starts[:, :, None] + np.arange(block)) % n
        terminal[i : i + m] = factors[indices.reshape(m, -1)[:, :n]].prod(axis=1) - 1
    if not np.isfinite(terminal).all():
        raise ValueError("Bootstrap wealth overflow")
    quantiles = np.quantile(terminal, [0.05, 0.5, 0.95]).tolist()
    counts, edges = np.histogram(terminal, bins=12)
    return Distribution(
        *quantiles, float((terminal < 0).mean()), counts.tolist(), edges.tolist()
    )


def validate(
    data: Data,
    model: Simulation,
    base: Parameters,
    search: Search,
    plan: Plan,
    progress: Progress | None = None,
) -> Validation:
    if not data:
        raise ValueError("Select a dataset")
    primary = next(iter(data.values()))
    dates = [b.timestamp for b in primary]
    if any([b.timestamp for b in bars] != dates for bars in data.values()):
        raise ValueError("Validation requires identical timestamps across assets")
    count = len(search.candidates(model.strategy, base))
    windows = plan.windows(len(primary), count)
    ex = model.execution
    fee = ex.commission_rate + plan.fee_bps / 10000
    slip = ex.slippage_rate + plan.slip_bps / 10000
    stresses = {
        "commission": replace(ex, commission_rate=fee),
        "slippage": replace(ex, slippage_rate=slip),
        "combined_delay": replace(
            ex, commission_rate=fee, slippage_rate=slip, delay_bars=ex.delay_bars + 1
        ),
    }
    steps = count + 1 + len(stresses)
    folds = []
    equity = {}
    wealth = model.initial_cash
    returns = []
    regimes = {"up": [], "flat": [], "down": []}
    stressed = {k: 1.0 for k in stresses}
    for i, (start, split, end) in enumerate(windows):

        def update(done: int, _total: int = 0) -> None:
            if progress:
                progress(i * steps + done, len(windows) * steps + 1)

        training = {s: bars[start:split] for s, bars in data.items()}
        ranked = optimize(training, model, base, search, update)
        winner = ranked.trials[0]
        if winner.excluded:
            raise ValueError(
                f"No eligible training trial in window {i + 1}. Check warm-up, filters and objective."
            )
        testing = {s: bars[split:end] for s, bars in data.items()}
        report = simulate(testing, model, winner.parameters)
        update(count + 1)
        test = summarize(report, winner.parameters, search)
        equity[report.start] = wealth
        for j, (stamp, r) in enumerate(report.returns.items(), split + 1):
            wealth *= 1 + r
            returns.append(r)
            equity[stamp] = wealth
            change = primary[j].close - primary[j - 1].close
            regimes["up" if change > 0 else "down" if change < 0 else "flat"].append(r)
        outcomes = {}
        for offset, (name, execution) in enumerate(stresses.items(), 2):
            cost = simulate(
                testing, replace(model, execution=execution), winner.parameters
            )
            outcomes[name] = cost.total_return
            stressed[name] *= 1 + cost.total_return
            update(count + offset)
        folds.append(
            Fold(ranked.start, report.start, report.end, winner, test, outcomes)
        )
    distribution = bootstrap(returns, plan.samples, plan.block, search.seed)
    if progress:
        progress(len(windows) * steps + 1, len(windows) * steps + 1)
    return Validation(
        folds,
        equity,
        wealth / model.initial_cash - 1,
        fmean(f.test.total_return > 0 for f in folds),
        sum(a.train.parameters != b.train.parameters for a, b in zip(folds, folds[1:])),
        len(primary) - windows[-1][2],
        distribution,
        {k: fmean(v) if v else None for k, v in regimes.items()},
        {k: v - 1 for k, v in stressed.items()},
    )
