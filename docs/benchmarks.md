# Research benchmarks

Run from the checkout with Python 3.12 in an activated virtual environment.

```sh
python -m pip install -e ".[performance]"
python examples/benchmark_research.py --bars 3000 --workers 2 --repeats 3 --profile
python examples/benchmark_vectorized.py --bars 20000 --repeats 5
```

## Measurements on 2026-12-15

Intel Core i5-7400 at 3.00 GHz, four logical CPUs, Windows 10 build 19045, CPython 3.12.7, NumPy 2.5.5, Pandas 3.1.2, Numba 0.68.1, llvmlite 0.50.0 and PyArrow 26.0.1. Elapsed times are median complete calls using perf_counter. Allocation peaks come from a separate tracemalloc pass in the parent process. They omit some native buffers and child allocations. Parent CPU time excludes spawned workers and Windows timer resolution is coarse. No timing threshold is asserted by tests.

| Workload | Wall seconds | Parent CPU seconds | Traced peak KiB |
| --- | ---: | ---: | ---: |
| SMA signals | 0.006943 | 0.015625 | 51.5 |
| Six portfolio trials, sequential | 0.557413 | 0.500000 | 3052.5 |
| Same trials, two spawned workers | 6.208075 | 0.015625 | — |
| Drawdown, Python | 0.107606 | 0.109375 | 11913.4 |
| Drawdown, NumPy | 0.026627 | 0.031250 | 11716.5 |
| Drawdown, Numba first call including import and JIT | 1.323608 | 0.812500 | — |
| Drawdown, Numba warm | 0.023412 | 0.031250 | 11716.7 |
| CSV read | 0.030126 | 0.031250 | 902.5 |
| Parquet read | 0.054884 | 0.062500 | 1685.8 |

The research script repeats a fictional 180-day seed-42 sample with fresh daily timestamps to reach 3,000 bars. Repetition creates artificial discontinuities. The benchmark measures computation only. Windows [3, 5, 8] × [15, 20], initial cash 1,000, long-only next-open execution, default zero costs, no benchmark, 365 observations per year and zero risk-free rate are held fixed. Every ranked trial field matched between sequential and parallel execution. Spawn includes creating and closing a fresh pool on each call. Each worker receives the slice once and then receives parameter dictionaries. Startup dominates this small grid, so the default stays sequential.

The initial cProfile run on the same grid at commit 59f1aa0 attributed 1.024 of 2.963 profiled seconds to rebuilding full close histories. The unprofiled median for the grid was 1.893559 seconds. After limiting extraction to the required window, reusing UTC date keys and using NumPy drawdowns, the grid median was 0.557413 seconds, with the same leading parameters (3, 20), Sharpe 0.397226 and 133 closed trades. In the new profile, portfolio coordination and marking led self time. For n bars and fixed window w, copying the entire prefix at every decision took O(n²) work. Reading the last w prices costs O(nw) total and O(w) temporary space. The strategy still retains its original O(n) history. Timings vary with background load.

Drawdowns use 300,000 positive marks including the list-to-array and return-to-list conversions. For 100, 120, 90 the running peaks are 100, 120, 120. Dividing each mark by its peak and subtracting one gives 0, 0, −0.25. NumPy accumulates maxima and reuses the peak buffer for division and scalar subtraction. Numba compiles a one-pass loop on demand and retains the compiled dispatcher in memory. Both methods run in O(n) time with O(n) output. The script checks exact agreement, including the first compiled call. The API uses NumPy to avoid compilation latency. Python users can request `drawdown_array(values, engine="numba")` from `quantengine.acceleration`.

Storage uses warm reads of the same 3,000 rows through the project loaders, including parsing and validation. CSV occupied 169,881 bytes versus 33,559 for Parquet. The latter also verifies its schema and computes a content summary. Small-file overhead and operating-system caching matter. Both returned exactly the original candles. The separate seed-2025 single-asset benchmark with 20,000 minute bars and a 0.1% fee measured 0.047820 seconds for the loop and 0.027736 for NumPy/Pandas, with identical final equity to six decimals (101.070156). These results describe one machine and dataset.
