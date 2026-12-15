"""Offline measurements. Run from the checkout with the performance extra."""

import argparse
import cProfile
import csv
import os
import platform
import pstats
import statistics
import tracemalloc
from dataclasses import replace
from datetime import timedelta
from importlib.metadata import version
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter, process_time

import numpy as np

from quantengine.synthetic import synthetic_candles
from quantengine.acceleration import drawdown_array
from quantengine.data import load_ohlcv_csv
from quantengine.optimization import Search, Simulation, optimize
from quantengine.performance import drawdown_series
from quantengine.storage import load_parquet, save_parquet
from quantengine.strategies import create_strategy


def measure(name, fn, repeats, *, memory=True):
    elapsed = []
    cpu = []
    for _ in range(repeats):
        start = perf_counter()
        begin = process_time()
        result = fn()
        cpu.append(process_time() - begin)
        elapsed.append(perf_counter() - start)
    peak = "n/a"
    if memory:
        tracemalloc.start()
        try:
            fn()
            peak = f"{tracemalloc.get_traced_memory()[1] / 1024:.1f}"
        finally:
            tracemalloc.stop()
    print(
        f"{name:20} wall={statistics.median(elapsed):.6f}s parent_cpu={statistics.median(cpu):.6f}s traced_peak={peak} KiB",
        flush=True,
    )
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=int, default=3000)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--profile", action="store_true")
    args = parser.parse_args()
    if (
        not 30 <= args.bars <= 100000
        or not 1 <= args.repeats <= 50
        or not 2 <= args.workers <= 4
    ):
        parser.error("Choose 30–100000 bars, 1–50 repeats and 2–4 workers")
    print(
        platform.platform(),
        platform.processor(),
        os.cpu_count(),
        "logical CPUs",
        platform.python_version(),
    )
    print({name: version(name) for name in ("numpy", "numba", "pyarrow")})
    print(vars(args), "synthetic seed 42, six SMA trials")
    repeats = args.repeats
    sample = synthetic_candles()
    bars = [
        replace(
            sample[i % len(sample)], timestamp=sample[0].timestamp + timedelta(days=i)
        )
        for i in range(args.bars)
    ]
    # Repeating the toy series creates discontinuities. It tests computation only.
    model = Simulation("moving_average_crossover")
    search = Search({"short_window": [3, 5, 8], "long_window": [15, 20]})

    def signals():
        strategy = create_strategy(model.strategy)
        return [strategy.on_close(b) for b in bars]

    def run(workers=1):
        return optimize({"A": bars}, model, {}, replace(search, workers=workers))

    measure("SMA signals", signals, repeats)
    serial = measure("sequential search", run, repeats)
    parallel = measure("spawn search", lambda: run(args.workers), repeats, memory=False)
    if serial != parallel:
        raise AssertionError("Ranked trial outcomes differ")
    print("top", serial.trials[0])
    if args.profile:
        profile = cProfile.Profile()
        profile.runcall(run)
        pstats.Stats(profile).strip_dirs().sort_stats("tottime").print_stats(10)

    path = [b.close for b in bars] * 100
    print(
        len(path), "equity observations, list input including validation and conversion"
    )
    reference = measure("Python drawdown", lambda: drawdown_series(path), repeats)
    fast = measure("NumPy drawdown", lambda: drawdown_array(path).tolist(), repeats)

    def jit():
        return drawdown_array(path, engine="numba").tolist()

    cold = measure("Numba first call", jit, 1, memory=False)
    warm = measure("Numba warm", jit, repeats)
    for curve in (fast, cold, warm):
        np.testing.assert_array_equal(reference, curve)

    with TemporaryDirectory() as directory:
        text = Path(directory) / "bars.csv"
        binary = text.with_suffix(".parquet")
        with text.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.writer(stream)
            writer.writerow(["timestamp", "open", "high", "low", "close", "volume"])
            writer.writerows(
                (b.timestamp.isoformat(), b.open, b.high, b.low, b.close, b.volume)
                for b in bars
            )
        save_parquet(binary, bars)
        print("CSV bytes", text.stat().st_size, "Parquet bytes", binary.stat().st_size)
        for name, read in (
            ("CSV", lambda: load_ohlcv_csv(text)),
            ("Parquet", lambda: load_parquet(binary)),
        ):
            if read() != bars or measure(name + " read", read, repeats) != bars:
                raise AssertionError(f"{name} candles changed")
    print("Rankings, drawdowns and round trips agree.")


if __name__ == "__main__":
    main()
