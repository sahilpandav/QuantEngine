"""Reproducible loop/array comparison; timing varies by machine."""

import argparse
import math
import random
import statistics
from datetime import datetime, timedelta, timezone
from time import perf_counter

from quantengine import (Candle, backtest_long_flat,
                         backtest_long_flat_vectorized, moving_average_signal)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bars", type=int, default=20_000)
    parser.add_argument("--repeats", type=int, default=5)
    args = parser.parse_args()
    if args.bars < 2 or args.repeats < 1:
        parser.error("bars must be >= 2 and repeats must be >= 1")

    start = datetime(2020, 1, 1, tzinfo=timezone.utc)
    candles = []
    generator = random.Random(2025)
    prior_close = 100.0
    for i in range(args.bars):
        opened = prior_close * (1 + generator.uniform(-0.01, 0.01))
        closed = opened * (1 + generator.uniform(-0.01, 0.01))
        candles.append(Candle(start + timedelta(minutes=i), opened,
                              max(opened, closed), min(opened, closed), closed, 100))
        prior_close = closed
    signals = moving_average_signal((candle.close for candle in candles), 5, 20)

    results = {}
    for name, function in (("loop", backtest_long_flat),
                           ("vectorized", backtest_long_flat_vectorized)):
        timings = []
        for _ in range(args.repeats):
            began = perf_counter()
            result = function(candles, signals, fee_rate=0.001)
            timings.append(perf_counter() - began)
        results[name] = (statistics.median(timings), result.equity[-1])

    loop_time, loop_equity = results["loop"]
    vector_time, vector_equity = results["vectorized"]
    if not math.isclose(loop_equity, vector_equity, rel_tol=1e-8):
        raise RuntimeError("The two engines disagree on final equity")
    print(f"bars={args.bars} repeats={args.repeats} fee_rate=0.001")
    print(f"loop median={loop_time:.6f}s final_equity={loop_equity:.6f}")
    print(f"vectorized median={vector_time:.6f}s final_equity={vector_equity:.6f}")
    print(f"loop/vectorized median ratio={loop_time / vector_time:.2f}x")


if __name__ == "__main__":
    main()
