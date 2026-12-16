# QuantEngine v1.0.0

A local research workspace for reproducing an experiment from its input candles through the portfolio ledger and downloadable report. The Python package can also be used independently.

## Highlights

- Normalize Binance, Yahoo and CSV histories or start offline with fictional daily bars.
- Explore nine strategies with vectorized, event-driven and shared-cash portfolio tools. Account for next-open execution, costs, sizing, risk limits and stale marks.
- Compare equity, drawdowns and holdings. Search parameters, evaluate later windows, stress costs and inspect bootstrap diagnostics.
- Save configuration JSON, replay a run and download HTML, JSON and CSV results. [View the demo](demo/tour.gif) or inspect the [example report](demo/report.json).

## Install

Download the source or clone the repository. In its root run `docker compose up --build` with Linux containers and open [the local dashboard](http://127.0.0.1:5173). Import [config.json](demo/config.json) and run Backtesting. See the [manual installation](../README.md#manual-installation) for Python 3.12 and Node 24. Start the API from the source checkout because its DEMO catalog reads the bundled examples directory.

## Verification

On Windows, 156 Python tests including optional Numba parity and eight frontend tests passed. Ruff, pip check, the installed import smoke check, wheel construction, TypeScript and the Vite production build passed. Chrome exercised backtesting, export, import, replay, search, validation, comparison, responsive layout and downloads. The fictional two-asset ledger reconciled to 946 cash plus 44 marked holdings. The separate crossover demo ended at 949.90.

[Linux CI verification](https://github.com/sahilpandav/QuantEngine/actions/runs/49766326970) passed clean Python and npm installs, both Docker builds, health-gated Compose startup and Chrome replay against the containers. Earlier runs exposed a Vite temporary-file permission failure and a smoke harness assumption about locally spawned processes. Both were corrected before this run.

Separate live probes returned two BTCUSDT daily bars from Binance and three MSFT daily bars from Yahoo. Automated checks use fictional or mocked data. No downloaded provider prices are included.

## Performance and limitations

On an Intel Core i5-7400 with Windows 10 and Python 3.12.7, six SMA trials over 3,000 synthetic bars took a median 0.557 seconds sequentially versus 6.208 seconds with two fresh workers. NumPy drawdown took 26.6 ms over 300,000 marks. See [benchmark methodology](benchmarks.md) for precision, versions and caveats.

Single-user, in-memory jobs reset on restart. Export results first. Bar data cannot establish exchange fills. Fractional positions use floating point. Adjustments and calendars depend on inputs. Short histories cannot establish predictive performance. Starlette warns about its httpx TestClient fallback. macOS and Windows Docker Desktop were not exercised. No hosted service or order routing is included.
