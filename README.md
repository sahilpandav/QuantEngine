# QuantEngine

[![Research checks](https://github.com/sahilpandav/QuantEngine/actions/workflows/ci.yml/badge.svg)](https://github.com/sahilpandav/QuantEngine/actions/workflows/ci.yml)

QuantEngine lets you test trading strategies on historical or fictional prices. Choose a strategy, set your starting cash and trading costs, then see each simulated trade and how your portfolio value changes. Everything runs locally.

**New here?** [Watch the 15-second demo](docs/demo/tour.gif) or [start with Docker](#docker-quick-start). You can also [use the Python engine on its own](#python-without-the-dashboard).

![Backtest results on fictional daily data](docs/demo/results.png)

[v1.0.0 release notes](docs/release-notes.md) · [Configuration](docs/demo/preview.png) · [Optimization](docs/demo/optimization.png) · [Validation](docs/demo/validation.png) · [Comparison](docs/demo/comparison.png) · [Mobile](docs/demo/mobile.png)

## Tech stack

| Layer | Technologies | What they do |
| --- | --- | --- |
| Research engine | Python 3.12, NumPy, pandas, optional Numba | Calculate indicators, simulate trades and measure portfolio performance |
| Market data | Binance, yfinance, CSV, PyArrow, exchange-calendars | Load prices, read Parquet files and check market sessions |
| Backend | FastAPI, Pydantic, Uvicorn | Validate requests, run research jobs and return results |
| Dashboard | React, TypeScript, Vite, Tailwind CSS | Build the forms and results screens |
| Charts and data | Lightweight Charts, TanStack Query, Zod | Display prices, track jobs and validate settings |
| Testing | unittest, Ruff, Vitest, Testing Library, Playwright | Check calculations, code quality and browser workflows |
| Local setup and CI | Docker Compose, GitHub Actions | Start both services and run automated checks |

## Docker quick start

Install Docker with Compose v2 and Linux containers. From a terminal run

```sh
git clone https://github.com/sahilpandav/QuantEngine.git
cd QuantEngine
docker compose up --build
```

Open the [dashboard](http://127.0.0.1:5173), [FastAPI interactive docs](http://127.0.0.1:8000/docs) or [health endpoint](http://127.0.0.1:8000/api/v1/health). The first build needs internet access. Both ports bind to loopback. To change limits, copy [.env.example](.env.example) to `.env` before starting Compose. Use `docker compose down` to stop and remove the containers.

**Save your results before stopping.** Restarting the API clears your runs and uploaded data. Download the report and settings, and keep your original CSV files.

## Research workspace

Try your first backtest in three steps.

1. Download the [example settings](docs/demo/config.json) using GitHub's raw download button.
2. Open **Backtesting**, click **Import**, choose the JSON file and click **Run backtest**.
3. Check the ending balance. The example starts with **$1,000** and ends at **$949.90**. See the [entry and exit explained by hand](docs/testing.md#from-a-strategy-signal-to-a-dashboard-result) and the [actual report](docs/demo/report.json).

This example uses eight fictional daily candles. It shows how costs and position limits affect a trade. For a longer experiment, choose **SYNTH** and open **Optimization** to compare strategy settings.

## What you can research

| Area | Capabilities |
| --- | --- |
| Data | Binance candles, Yahoo daily prices via yfinance, OHLCV CSV, fictional fixtures, UTC checks, gap detection, content fingerprints, CSV and Parquet caches |
| Indicators | SMA, EMA, Wilder RSI, ATR, Bollinger bands, MACD, rolling volatility and Z-score, rate of change and Donchian channels |
| Strategies | Buy and hold, SMA crossover, trend following, mean reversion, momentum, price and volatility breakouts, EMA trend and RSI reversion |
| Simulation | Single-asset loop, vectorized and event-driven paths. Multi-asset portfolio simulation with shared cash, size limits, stops, drawdown control, fees, spread, slippage, volume participation and optional impact |
| Analytics | Equity, drawdown, risk-adjusted returns, tail risk, trade P&L, exposure, concentration, correlations and [run comparisons](docs/research.md#portfolio-analysis-and-run-comparison) |
| Research | [Grid and seeded random search](docs/research.md), sensitivity analysis, [chronological holdouts, walk-forward validation, block bootstrap and cost stress](docs/research.md#validation-on-later-bars) |

[Follow one signal through all 17 components and practice interview questions](docs/engine-guide.md#follow-a-signal-through-quantengine).

## System architecture

```mermaid
flowchart LR
  UI[React + TypeScript] -->|JSON or CSV| API[FastAPI + Pydantic]
  Sources[CSV / Binance / Yahoo / fictional] --> Catalog[Validated snapshots]
  API --> Catalog
  API -->|202 and run ID| Jobs[Bounded local queue]
  Catalog --> Jobs
  Jobs --> Engine[Python portfolio engine]
  Engine --> Signals[Indicators and close signals]
  Signals --> Execution[Risk checks and later fills]
  Execution --> Ledger[Cash and holdings]
  Ledger --> Reports[Analytics and research reports]
  Reports -->|Status and result API| UI
  UI --> Files[JSON / HTML / CSV]
```

The dashboard sends your settings to FastAPI. Docker Compose connects the dashboard to the API at `backend:8000`. A worker resolves the configuration against validated snapshots. At each timestamp eligible sells precede buys, then close marks update equity. New decisions wait for a later eligible open. The browser polls by run ID. The engine owns all financial calculations. [Explore the code and APIs](docs/engine-guide.md).

## Manual installation

Use Python 3.12 and Node 24. From the cloned repository create an environment.

**Windows PowerShell**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux or macOS shell**

```sh
python3.12 -m venv .venv
source .venv/bin/activate
```

**Both** — install and start the API from the repository root.

```sh
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

In another terminal at the repository root run `npm --prefix frontend ci` then `npm --prefix frontend run dev`. Open the same dashboard and API links above. The requirements file installs the local project with API, development and Numba support. [pyproject.toml](pyproject.toml) lists the Python packages and [constraints.txt](constraints.txt) pins versions. npm uses [package-lock.json](frontend/package-lock.json). The local Vite dev server proxies to loopback.

## Python without the dashboard

Install just the engine with `python -m pip install -c constraints.txt .`. From the checkout run

```python
from quantengine import CsvProvider, backtest_long_flat_vectorized, moving_average_signal

bars = CsvProvider("examples/sample_prices.csv").load()
signals = moving_average_signal([bar.close for bar in bars], 2, 3)
run = backtest_long_flat_vectorized(bars, signals, initial_cash=1000, fee_rate=0.001)
print(round(run.equity[-1], 2))  # 499.0
```

This example invests all available cash at the next open. The dashboard example above limits position size. Both use the same [fictional prices](examples/sample_prices.csv). See the [portfolio example](examples/portfolio_report.py) for shared capital.

## Verification and performance

With the manual dependencies installed, stop local servers and run

```sh
python -m unittest discover -s tests
ruff check backend quantengine examples scripts tests
python -m pip check
python -m pip wheel --no-deps . -w dist
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run smoke
```

The build runs TypeScript and Vite. The smoke test uses installed Chrome and starts both servers. Set `QE_EXTERNAL=1` for a fresh running Compose stack. [CI](.github/workflows/ci.yml) runs independent Python, frontend and Compose checks on pushes and pull requests. It has read-only repository permissions.

**Measured on an Intel Core i5-7400, four logical CPUs, Windows 10, Python 3.12.7.** Six SMA portfolio trials over 3,000 synthetic bars took a median 0.557 s sequentially and 6.208 s with two fresh worker processes. Process startup outweighed the parallelism. On 300,000 equity values Python drawdown took 107.6 ms, NumPy 26.6 ms and warm Numba 23.4 ms. First-call Numba took 1.324 s. [Workloads, versions and reproduction commands](docs/benchmarks.md).

## Limitations

- Single-user local research only. Keep both services on loopback. There are no accounts, durable job storage or live orders.
- Long/flat candle simulation cannot reconstruct intrabar order priority, liquidity or exchange fills. Missing bars can leave stale marks. Floating-point quantities do not enforce exchange lot sizes.
- Uploaded price adjustments are unknown. Check provider adjustments, calendars, data rights and availability before reuse. Action records do not automatically credit the portfolio.
- Small samples and parameter searches can produce misleading rankings. Undefined metrics can be absent. Fictional results demonstrate accounting only.

## Author and license

Built by [Sahil Pandav](https://github.com/sahilpandav). License selection pending.
