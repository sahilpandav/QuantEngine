# Engine and workspace reference

[Follow a signal through QuantEngine](#follow-a-signal-through-quantengine)

## Architecture and development status

The importable `quantengine` package contains market-data loading, calculations,
signals, a small backtest, and performance measures. `examples/run_backtest.py`
connects them for a command-line research run:

```text
Binance or CSV candles → validated data → close-time signals
    → next-candle-open simulation → equity and trade analysis → CLI/CSV report
```

The loop, NumPy/Pandas and event runners model a single long/flat asset.
The portfolio runner combines multiple assets with shared cash, configurable
risk limits, execution costs and performance reporting. The Python package
runs independently of any web application.

## Research workspace

The [offline testing guide](testing.md) traces a two-asset portfolio from
CSV upload to the downloaded report. It includes a hand-calculated ledger,
PowerShell commands and a map of the automated checks.

[Measured performance and reproduction commands](benchmarks.md) cover profiling, memory, Python, NumPy, optional Numba, multiprocessing and storage.

[Portfolio analysis and comparison](research.md#portfolio-analysis-and-run-comparison) covers independent runs, holdings, concentration, matched return correlations, offline HTML exports, EMA and RSI rules and optional volume impact.

See the [parameter search guide](research.md) for bounded grid and seeded random searches, scoring, sensitivity plots and replay. The [validation guide](research.md#validation-on-later-bars) covers chronological splits, walk-forward selection, cost stress and block bootstrap diagnostics.

The [dashboard walkthrough](testing.md#from-a-strategy-signal-to-a-dashboard-result) follows one backtest
from browser inputs through the Python ledger and back to the charts. It includes
a hand calculation for the eight fictional DEMO candles and a replay exercise.
The longer SYNTH sample is also fictional. Use **Market data** to upload a CSV
or request provider history. **Backtesting** configures the registered strategies,
execution costs, sizing, risk limits and benchmark. **Run history** reopens results.

Start the local API below. In a second terminal, use Node 24 and npm from the
repository root to open the React workspace.

```powershell
cd frontend
npm ci
npm run dev
```

Visit [the local workspace](http://127.0.0.1:5173). Vite proxies `/api` to
port 8000. TanStack Query caches server records. Tailwind utilities and shared
CSS tokens control spacing, color and layout. The strategy library, market
data catalog and history use the current API session. Run `npm test` for
Vitest and React Testing Library checks and `npm run build` for type checking
and the production bundle. The bundle requires its own API reverse proxy when
served outside Vite.

Run `npm run smoke` in `frontend` with the Python virtual environment on PATH,
Chrome installed and ports 8000 and 5173 available. The Playwright test starts
both services, checks the fictional portfolio, exports and replays settings,
opens history, checks the mobile layout, runs optimization and validation,
and verifies a filtered fills CSV against the full two-asset report. It shuts
down its servers afterward. Set `QE_BROWSER=msedge` to use Edge instead.

## Local research API

From the repository root, with a Python 3.12+ virtual environment, run

```powershell
.\.venv\Scripts\python.exe -m pip install --editable ".[api,dev]"
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open [interactive API docs](http://127.0.0.1:8000/docs). Under `/api/v1`, list
`/data/datasets` and `/strategies`. POST to `/backtests` with a dataset ID
from the list. The bundled DEMO and SYNTH series are fictional.

```json
{
  "datasets": ["REPLACE_WITH_DATASET_ID"],
  "strategy": "moving_average_crossover",
  "parameters": {"short_window": 2, "long_window": 3},
  "execution": {"commission_rate": 0.001},
  "risk": {"sizing": "risk", "risk_per_trade": 0.01, "stop_loss": 0.1},
  "benchmark": "buy_and_hold",
  "periods_per_year": 365
}
```

HTTP 202 means accepted. Poll `/backtests/{id}/status`, then fetch
`/backtests/{id}/report` on completion. POST to `/backtests/{id}/cancel`
to stop. Progress counts processed timestamps, followed by analysis. Reports
include the resolved configuration, package version, strategy source hash,
dataset fingerprints, selected candles, fills, orders, decisions and metrics.
Preserve the code revision and original datasets for replay. The engine is deterministic.

POST UTF-8 candle bytes as `text/csv` to `/data/upload?symbol=ABC&interval=1d`
or use `/data/download` for Yahoo daily or Binance spot history. Both date
selectors include the end date. Backtest filters use UTC dates. CSV interval checks
assume a continuous market, so closures may appear as gaps. Yahoo session coverage
is unchecked here. Choose a suitable annualization frequency and consistent quote
currency and adjustments. Currency is a label, without FX conversion. Rates are
decimal fractions (0.001 means 0.1%). Buy-and-hold uses the first asset with
the same cash and execution settings and requires matching timestamps.

Use **one local worker for one trusted user**. All datasets and runs share
process memory and disappear on restart. Keep the API on loopback. The checkout
supplies the sample CSV. Defaults allow 1 MiB per request, 20 datasets, 5,000
bars per dataset and per run, eight assets, four active or queued jobs, and 20
recent runs. Old completed jobs expire first. A single background worker checks
cancellation and a 30-second deadline between timestamps and analysis stages.
This is a cooperative limit. Provider calls have separate network behavior.
Set process environment variables from [.env.example](../.env.example) to tune limits.

## Portfolio risk and performance reports

Run the offline example from the repository root after installing the package.

```powershell
.\.venv\Scripts\python.exe examples\portfolio_report.py
```

The [worked example](../examples/portfolio_report.py) loads fictional daily candles,
sizes a moving-average entry by its stop distance, compares it with buying and
holding the same asset, and prints a JSON report. See the [research guide](research.md#portfolio-research-in-python)
for the sizing rules, execution assumptions, metric definitions and hand calculations.

## Vectorized backtest

`backtest_long_flat_vectorized(candles, signals, fee_rate=0.001)` returns
input-aligned arrays of close positions, trade turnover, gross and net returns,
fee factors, and gross and net equity. A signal of `1` requests long, `0`
requests flat, and `None` keeps the prior target. The signal is shifted one
bar before a position change, so the first possible fill is the second open.

```python
from quantengine import backtest_long_flat_vectorized, moving_average_signal

signals = moving_average_signal([c.close for c in candles], 5, 20)
result = backtest_long_flat_vectorized(candles, signals, fee_rate=0.001)
print(result.equity[-1])
```

For each bar after the first, the gross equity factor is the prior-close to
current-open move when previously long, times the current-open to close move
when newly long. A buy multiplies equity by `1/(1+fee_rate)`; a sale by
`1-fee_rate`. The first close starts at initial cash. Fractional units and
all-in trading match the existing loop; no forced final sale is assumed.
The calculation uses NumPy arrays and a Pandas shift/forward-fill for position
alignment. `None` before the first signal stays flat. `gross_equity` is a
counterfactual curve with the *same positions* and zero fees.

Run `python examples/benchmark_vectorized.py --bars 20000 --repeats 5` for a
repeatable synthetic input and local timing comparison. Performance depends on
machine, data size, and library versions. The model remains single-asset,
long-only, unleveraged, and candle-level; it does not model intrabar execution,
slippage, spread, volume, dividends, or corporate-action accounting.

## Event-driven foundation

`run_event_backtest(candles, strategy)` consumes a `StrategyHandler` subclass.
The historical handler emits an open event containing only the open price,
then a close event containing the completed candle. The coordinator drains an
event queue: close → signal → pending order → next open fill. A strategy receives
only one completed candle at a time, so its handler cannot inspect a later bar
through this interface. The single-asset runner provides a reference for the portfolio simulator.

## Strategy registry

`list_strategies()` returns names, descriptions, required indicators, and typed
parameter definitions with defaults and bounds. `create_strategy(name, **params)`
validates inputs and creates a strategy for the event runner. Built-ins are buy
and hold, moving average crossover, trend following, mean reversion, momentum,
price breakout, and volatility breakout. Each uses only the completed candle
and prior stored candles. A Python user can subclass `RegisteredStrategy` and
register a trusted class. The registry is a discovery interface; it does not
run submitted source code.

## Orders and simulated execution

`OrderManager` tracks created, submitted, accepted, partially filled, filled,
cancelled, rejected, and expired states. `ExecutionSimulator` supports market,
limit, stop, sell stop-loss, and sell take-profit orders. `ExecutionConfig`
sets percentage/fixed commissions, percentage/fixed adverse slippage, an
assumed spread, bar delay, and maximum candle-volume participation. A signal
submitted after close is eligible no earlier than the next bar.

Market orders use the next eligible open. A limit or stop crossed by an open
gap uses that open; otherwise a high/low touch uses the specified threshold.
Adverse slippage cannot violate a limit price. Partial fills use an explicit
fraction of reported candle volume, which is only a simulation cap: OHLCV does
not reveal the intrabar sequence, available order-book liquidity, or queue
position. Conflicting conditional orders need an explicit policy before use.

## Multi-asset portfolio

`Portfolio` records shared cash, each asset's units, average entry price,
fee-inclusive cost basis, realized P&L, total fees, and closed-position records.
`mark_to_market()` returns a dated snapshot with cash, market value, equity,
unrealized P&L, exposure, allocations, and assets carried on stale marks.
The invariant is `equity = cash + sum(units × last known close)`; realized plus
unrealized P&L reconciles to equity minus initial cash.

`run_portfolio_backtest(data, strategies)` joins per-asset completed candles
chronologically, processes eligible market orders at opens, calls each strategy
at its completed close, and records one portfolio snapshot per timestamp. It
uses the prior completed bar's volume for an open-time participation estimate.
New buys use a fraction of cash based on the signal close; a price gap or a
competing order may cause rejection. Sells are processed before buys, then by
symbol. Remaining orders expire at the end of the bounded run. Conditional
orders are available through the order API. The portfolio runner uses market
orders, including exits triggered by completed closes.

The first live provider is Binance Spot public market data:

```python
from quantengine import fetch_binance_klines

candles = fetch_binance_klines("BTCUSDT", interval="1d", limit=100)
print(candles[0])
```

This fetches at most one page (1,000 candles maximum), excludes the unfinished
current candle, and requires network access. It uses Binance's public market
data endpoint without an API key. A one-page response is not a complete
historical dataset.

## Market-data provider interface

`MarketDataProvider.load()` gives the CLI and research scripts one way to load
chronological `Candle` records. The existing sources are wrapped by
`CsvProvider`, `ParquetProvider`, `BinanceRecentProvider`,
`BinanceHistoryProvider`, and `YahooDailyProvider`:

```python
from quantengine import CsvProvider, BinanceRecentProvider

offline_candles = CsvProvider("examples/sample_prices.csv").load()
recent_candles = BinanceRecentProvider("BTCUSDT", "1d", 100).load()
```

Each provider keeps its own settings. CSV still uses the validated loader;
Binance still uses its public fetch functions and excludes unfinished candles.
Historical Binance requests can use `BinanceHistoryProvider` with a cache
directory and optional refresh. All providers may return an empty list and do
not fill missing market intervals. A local CSV cannot establish whether its
last candle was unfinished when the file was created. The backtester consumes
`Candle` records and does not need to know which provider supplied them.

## Yahoo, Parquet, resampling, and session checks

Install with `python -m pip install -e .`. `yfinance` supplies public Yahoo
history, `pyarrow` handles Parquet storage, and `exchange-calendars` supplies
exchange session dates. Downloaded market datasets are not committed; check
vendor rights before redistributing prices.

Yahoo support is deliberately limited to **daily** equity/ETF bars with an
inclusive start and exclusive end. The end must exclude the current session.
`auto_adjust=True` requests OHLC adjusted for splits and dividends; `False`
requests Yahoo OHLC that is still split-adjusted but not dividend-adjusted.
`load_dataset()` keeps dividend and split records for
inspection, while `load()` supplies only candles to the common engine API.
The existing backtester does not credit dividends or change share quantities
for splits. Volume is preserved as Yahoo reports it. Vendor history can be
revised; `refresh=True` deliberately replaces a cached snapshot.

```python
from datetime import date
from quantengine import YahooDailyProvider, inspect_daily_sessions

provider = YahooDailyProvider(
    "SPY", date(2024, 1, 2), date(2024, 2, 1), cache_dir="data/cache"
)
dataset = provider.load_dataset()  # candles and corporate-action records
coverage = inspect_daily_sessions(dataset.candles, "XNYS",
                                  date(2024, 1, 2), date(2024, 2, 1))
print(coverage.missing_sessions)
```

Choose the calendar for the asset's exchange; `XNYS` is not a universal Yahoo
calendar. The check distinguishes scheduled sessions from weekends and
holidays, and reports missing or unexpected daily dates without filling them.
It does not verify vendor prices or analyze intraday halts.

```python
from datetime import timedelta
from quantengine import load_parquet, resample_fixed, save_parquet

save_parquet("data/cache/my-bars.parquet", dataset.candles)
assert load_parquet("data/cache/my-bars.parquet") == dataset.candles

# For a complete, UTC-aligned, continuous-market hourly series:
two_hour_bars = resample_fixed(hourly_candles, timedelta(hours=1),
                               timedelta(hours=2))
```

Resampling takes the first open, maximum high, minimum low, last close, and
sum of volume. It rejects missing source candles and partial buckets. Fixed
UTC intervals are intended for continuous markets, not equity sessions or
variable-length months. Parquet reads check the schema and candle values.
Yahoo's cache uses Parquet bars and a JSON manifest for the query, content
hash, and corporate actions. The existing Binance history cache remains CSV;
its candles can also be exported with `save_parquet`.

The CLI accepts `.parquet` input and Yahoo daily requests:

```powershell
python -m examples.run_backtest --yahoo-symbol SPY --start 2024-01-02 --end 2024-02-01
python -m examples.run_backtest examples/sample_prices.csv --save-parquet data/cache/sample.parquet
```

Yahoo's [history documentation](https://ranaroussi.github.io/yfinance/reference/yfinance.price_history.html)
describes its date bounds and intraday limits; this implementation exposes
daily history only. See [Apache Arrow Parquet](https://arrow.apache.org/docs/python/parquet.html)
and [exchange-calendars](https://pypi.org/project/exchange_calendars/) for
the storage and session definitions.

## Dataset content summary

`summarize_candles(candles)` returns the candle count, first and last UTC
timestamps, and a versioned SHA-256 fingerprint of the ordered OHLCV content.
The CLI prints this fingerprint alongside its data-source label:

```python
from quantengine import summarize_candles

summary = summarize_candles(offline_candles)
print(summary.candle_count, summary.content_sha256)
```

The same candle values have the same fingerprint even if their timestamps were
originally written with different timezone offsets or were saved and reloaded
from CSV. Changing a price or volume will normally change the fingerprint. The summary
checks timestamp order and OHLCV consistency, but a fingerprint cannot prove
that market data is authentic or complete. It does not include source, symbol,
timeframe, adjustment policy, strategy settings, or the backtest configuration.
Those must be recorded separately to reproduce a full research run.

Each provider can describe its **requested source settings** separately from
the candle fingerprint:

```python
request = CsvProvider("examples/sample_prices.csv").describe_request()
print(request.to_dict())
```

The description includes a source and mode, request parameters, and the known
price-adjustment policy. A CSV file's adjustment policy is `unknown` unless
its creator documents it elsewhere. Binance Spot candles are labeled as raw
Spot OHLCV. These are request details, not proof that a live fetch happened or
that a historical cache was hit. A relative CSV path also depends on the
working directory, and a recent-candle request changes with time. Reproducing
a full backtest still requires its complete configuration and data snapshot.

For a bounded historical range, use timezone-aware start and end dates:

```python
from datetime import datetime, timezone
from quantengine import fetch_binance_history

candles = fetch_binance_history(
    "BTCUSDT", "1d",
    datetime(2024, 1, 1, tzinfo=timezone.utc),
    datetime(2024, 2, 1, tzinfo=timezone.utc),
)
```

The start is included and the end excluded. The function pages through Binance
data, with a 100-page safety cap, and keeps only completed candles. It does not
fill missing intervals or cache downloads. A range before a symbol's listing
may return no candles.

To save an exact historical query as a local CSV snapshot, choose a cache
directory:

```python
from quantengine import cached_binance_history

candles = cached_binance_history(
    "BTCUSDT", "1d",
    datetime(2024, 1, 1, tzinfo=timezone.utc),
    datetime(2024, 2, 1, tzinfo=timezone.utc),
    cache_dir="data/cache",
)
```

The first call downloads and writes a CSV file; later calls with the same
symbol, interval, and date range load it through the validated CSV loader.
Snapshots do not expire automatically. Pass `refresh=True` to download and
replace one, especially for a range near the present. Different ranges get
different files. An empty result is cached as a CSV with a header.

## Run the first component

From the project root in PowerShell, create and use the virtual environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --editable ".[api,dev]"
.\.venv\Scripts\python.exe scripts\smoke_package.py
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\ruff.exe check backend quantengine examples scripts tests
.\.venv\Scripts\python.exe -c "from quantengine import arithmetic_returns, cumulative_returns; print(cumulative_returns(arithmetic_returns([100, 105, 102])))"
```

The editable install makes `quantengine` importable from outside the project
directory while reflecting local source edits. `pyproject.toml` declares
Setuptools as a build dependency and the market-data libraries as
runtime dependencies. The math modules use the Python standard library.
The smoke script verifies the installed package metadata and
a hand-calculated 5% return. It does not replace the financial correctness
tests or prove that the full planned platform is complete.
The optional `dev` install adds Ruff for source checks; it is not needed to
import or run the engine. Ruff checks basic source errors and unused names.
The unit tests still provide the evidence for financial behavior.

`arithmetic_returns` expects chronological, finite, positive prices with a
consistent corporate action adjustment policy. It returns one fewer result than
the number of prices. Each result is a decimal return: `0.05` means 5%.
Empty or one price input produces no returns. Invalid prices raise `ValueError`.

`cumulative_returns` compounds chronological decimal period returns. Its first
output is the first period return. Empty input produces an empty list, and
nonfinite returns raise `ValueError`. A -100% return leaves zero initial value;
later percentage returns cannot restore it. Financial meaning for returns below
-100% depends on a future leverage and portfolio accounting model.

`log_returns` calculates natural-log price ratios. Log returns add across
consecutive periods; convert their sum to a simple return with `math.expm1`.
They require positive prices, so a total loss has no finite log return.

`mean`, `variance`, and `standard_deviation` accept finite observations. For
variance and standard deviation, `ddof=1` uses the sample denominator `n-1`
and is the default; `ddof=0` uses the population denominator `n`. Sample
variance requires at least two observations. None of these functions annualize
results or infer an asset's trading calendar.

## Financial mathematics

The math functions operate on finite numerical observations. Return inputs are
decimal fractions, so `0.02` means 2%. Paired lists must be aligned by the
caller; equal lengths alone do not establish matching dates. Annualized
functions require an explicit number of equally spaced periods per year:

```python
from quantengine import (
    annualized_geometric_return, correlation, rolling_z_scores,
)

annualized_geometric_return([0.10, 0.10], periods_per_year=2)  # 0.21
correlation([0.01, 0.02, 0.03], [0.02, 0.04, 0.06])  # 1.0
rolling_z_scores([1, 2, 3], window=3)  # [None, None, about 1.225]
```

The complete formulas, hand calculations, edge cases, and limitations are in
`LEARNING_LOG.md` in this local workspace. That file is intentionally ignored
by Git. Rolling functions use only current and past values, and return `None`
during warm-up. A whole-series Z-score should not be used to generate
historical signals because it would include future observations. Normal-model
probabilities do not imply that market returns are normally distributed.

## Indicator engine

The engine provides SMA, SMA-seeded EMA, Wilder RSI, Wilder ATR, Bollinger
Bands, MACD, rolling volatility, rolling Z-score, rate of change, and Donchian
Channels. All outputs align with the input series. Initial values without the
required history are `None`; a constant rolling window has an undefined
Z-score and also returns `None`.

```python
from quantengine import (bollinger_bands, exponential_moving_average,
                         relative_strength_index)

prices = [10, 11, 12, 11, 13]
exponential_moving_average(prices, 3)  # [None, None, 11.0, 11.0, 12.0]
relative_strength_index(prices, 2)     # [None, None, 100.0, 50.0, ...]
bands = bollinger_bands(prices, 3)
print(bands.middle, bands.upper, bands.lower)
```

The indicators use completed input bars. A value using the current close may
inform a trade only after that close is known; the existing backtest executes
close signals at the next candle's open. ATR and Donchian Channels require
`Candle` values. Donchian Channels include the current bar, while the separate
`breakout_signal` compares the close against *prior* bars. Rolling volatility
uses simple returns, sample standard deviation, and a caller-supplied
`periods_per_year`. Bands use population price standard deviation. Indicator
values describe observed prices; they do not establish predictive power or
model fills, spreads, or transaction costs.

## CSV market data

Use columns `timestamp,open,high,low,close,volume`, in chronological order.
Timestamps must be ISO 8601 with a timezone offset, such as
`2025-01-01T09:30:00+05:30` or `2025-01-01T04:00:00Z`. The loader converts
them to UTC and rejects duplicate or descending timestamps, invalid OHLC
relationships, nonpositive prices, and negative volume. It does not infer
missing intervals or adjust corporate actions.

```python
from quantengine import load_ohlcv_csv

candles = load_ohlcv_csv("prices.csv")
```

This component does not fetch data or account for dividends, splits, fees,
slippage, or portfolio cash flows. Those policies will be specified as the
relevant components are introduced.

To inspect missing timestamps when the market should produce candles at a
**fixed, continuous interval**, supply that interval explicitly:

```python
from datetime import timedelta
from quantengine import find_interval_gaps

gaps = find_interval_gaps(candles, timedelta(days=1))
for gap in gaps:
    print(gap.expected, gap.observed)
```

For January 1, 2, and 4 daily candles, this reports January 3 as the next
expected UTC timestamp and January 4 as the observed one. It does not create
a January 3 candle. The function also rejects duplicate, out-of-order, or
too-closely-spaced timestamps. Use it only when a fixed interval is appropriate,
such as continuous crypto data; weekends, market holidays, and calendar months
need market-specific calendar rules that are not implemented yet. It cannot
detect missing candles before the first or after the last observation.

## Simple moving average

`simple_moving_average` accepts chronological, finite, positive prices and a
positive integer window. Each output averages the current price and the
previous `window - 1` prices. The result has the same length as the input;
positions without enough prices are `None`.

```python
from quantengine import simple_moving_average

simple_moving_average([10, 20, 30, 40], window=3)
# [None, None, 20.0, 30.0]
```

For candle data, pass `[candle.close for candle in candles]`. A moving average
is a calculation, not a trading signal or backtest. Its value at a position
uses no prices from later positions.

## Moving average signal

`moving_average_signal` compares a short and long simple moving average. It
returns `1` when the short average is above the long average and `0` when it
is equal or below. Before the long average has enough prices, it returns
`None`. The short window must be smaller than the long window.

```python
from quantengine import moving_average_signal

moving_average_signal([10, 10, 10, 20, 30, 20, 10], 2, 3)
# [None, None, 0, 1, 1, 1, 0]
```

A signal at a candle close can only be acted on after that close. The backtest
below applies it at the next candle's open and can account for trading fees.

## Long/flat backtest

`backtest_long_flat` runs a minimal all-in or all-out simulation using candles
and aligned signals. A signal from candle `i` executes at candle `i + 1`'s
open. `1` buys with all available cash, `0` sells all held units, and `None`
leaves the position unchanged. Repeated `1` or `0` values do not repeat a trade
when the portfolio is already in that state.

```python
from quantengine import backtest_long_flat, moving_average_signal

signals = moving_average_signal([candle.close for candle in candles], 5, 20)
result = backtest_long_flat(candles, signals, initial_cash=1000, fee_rate=0.001)
print(result.equity[-1], result.trades)
```

`result.equity` gives cash plus held units valued at each candle close.
`result.trades` records each buy or sell, including its fee. `result.cash` and
`result.units` show the final holdings. A buy spends cash on units plus a fee;
a sell deducts the fee from proceeds. Any position still open at the end is
valued at the final close without a forced sale. The model has no slippage,
spread, dividends, borrowing, or portfolio cash flows. It is a teaching
simulation, not a live trading system.

Each sell trade also records `realized_pnl`: its sale proceeds after the sell
fee minus the full cost of the preceding buy, including its buy fee. A buy
trade has no realized P/L. `result.realized_pnl` totals completed trades;
`result.unrealized_pnl` compares the final close value of any open position
with its purchase cost. The latter does not deduct a future selling fee.
Together they equal final equity minus starting cash, apart from floating
point rounding.
`result.snapshots` records the cash, units, and equity after each candle's
close, aligned with `result.equity`.

## Drawdown

`drawdown_series` compares each equity value with the highest value seen so
far. It returns `0` at a new high and a negative decimal below that high.
`maximum_drawdown` returns the largest loss as a positive decimal.

```python
from quantengine import drawdown_series, maximum_drawdown

drawdown_series([100, 120, 90, 130, 104])
# [0.0, 0.0, -0.25, 0.0, -0.2]
maximum_drawdown([100, 120, 90, 130, 104])
# 0.25, meaning a 25% fall from a prior peak

# Backtest results can be passed in directly:
maximum_drawdown(result.equity)
```

Equity must start above zero and remain nonnegative. A zero later value is a
100% drawdown. An empty series has no maximum drawdown and raises `ValueError`.

## Run the full Binance-to-result flow

From the project root, fetch recent completed Binance Spot BTCUSDT daily
candles and run the moving-average strategy:

```powershell
python -m examples.run_backtest
```

The command calls Binance's public market-data endpoint directly through
Python's standard library. No Binance Python package or API key is required.
It requests up to 200 recent candles by default; the unfinished current
candle is excluded. To change the market or strategy, use options such as
`--symbol ETHUSDT --interval 1d --short 5 --long 20 --fee-rate 0.001`.
Add `--show-candles` to print the actual timestamp, open, high, low, close,
and volume values used by the backtest. Recent-candle requests are fetched
each run and are not saved automatically.

To save the complete backtest timeline for inspection in a spreadsheet:

```powershell
python -m examples.run_backtest --output results/btc-backtest.csv
```

Each output row contains an OHLCV candle, the signal calculated at that
candle's close, any trade executed at that candle's open from the preceding
signal, and the strategy's closing cash, units, and equity. It also contains
the breakout strategy's signal, trades, and closing equity, plus the buy and hold
benchmark's closing equity. This is a results file; it does
not change the Binance data source or place any trade.

The command also compares the moving-average strategy with a breakout
strategy on the same candles, starting cash, and fee rate. At each close,
breakout signals long if that close exceeds every high from the preceding
20 candles, or flat if it falls below every preceding low. Otherwise it keeps
its prior signal. Use `--breakout-lookback 10` to change the window. It waits
for a full prior window and its first breakout before entering a position;
both strategies execute signals at the next candle's open. The comparison
reports final equity, return, maximum drawdown, completed trades, and fees.

For a fixed historical period, specify UTC dates. The end date is excluded:

```powershell
python -m examples.run_backtest --symbol BTCUSDT --interval 1d --start 2024-01-01 --end 2025-01-01
```

This downloads the exact range on the first run and saves a CSV snapshot in
`data/cache`. The same command reuses the snapshot; add `--refresh` to fetch
it again. The cache makes repeated research runs use identical candles.

For an offline demonstration, use the included eight-candle sample:

```powershell
python -m examples.run_backtest examples/sample_prices.csv --short 2 --long 3
```

The script obtains OHLCV candles, calculates closing-price signals, executes
them at the following candle's open, and prints trades, final equity,
profit/loss, total return, and maximum drawdown. It also runs a buy and hold benchmark with
the same starting cash and fee rate. Both simulations can first buy at the
second candle's open, so the reported return difference compares them over the
same period. The benchmark keeps its position through the final close and does
not pay a selling fee. With fewer than two candles, neither can enter a trade.
The sample is deliberately small and illustrative; it is not market data.
The optional CSV path accepts any file supported by `load_ohlcv_csv`,
including a snapshot saved by `cached_binance_history`. Use `--initial-cash`
and `--fee-rate` to change the simulation inputs.

The trade performance section counts each buy followed by a sell as one
completed trade. Wins and losses use realized P/L after both fees; trades with
exactly zero P/L are breakeven and excluded from the win rate. If there are no
wins or losses, win rate is shown as `n/a`. Fees paid includes any open
position's entry fee. Exposure is the fraction of candle closes at which the
strategy held units, so it counts candles rather than elapsed clock time.

# Follow a signal through QuantEngine

Start with [the DEMO experiment](testing.md#from-a-strategy-signal-to-a-dashboard-result). The fourth close is 20 after three closes at 10. The two-bar SMA is (10 + 20) / 2 = 15. The three-bar SMA is (10 + 10 + 20) / 3 = 13.33. The fast average is higher. Only after this close can the strategy request entry. The next open is 20. The identical price hides a one-bar timing difference, so test the timestamp too.

| Component | What to explain at the keyboard |
| --- | --- |
| Market data | Providers normalize OHLCV. Reject invalid prices and timestamps. Flag gaps, retain adjustment metadata and fingerprint snapshots. Identical symbols can refer to different histories. |
| Mathematics | A simple return is current value divided by prior value minus one. Compound growth factors. A 10% gain and 10% loss turn 100 into 99. |
| Indicators | Rolling windows use only available history. A missing warm-up value cannot be interpreted as a zero measurement. |
| Strategies | Registry metadata defines parameters. A strategy chooses a target. The portfolio decides what it can afford. |
| Simulation | The vectorized path shifts targets to later opens. The event path processes updates in order. Compare equivalent timing, sizing and costs before comparing results. |
| Execution | A fill records quantity, base price, adverse adjustments and commission. A stop triggered at the close can gap beyond its threshold. Prior volume is only a participation proxy. |
| Portfolio | Equity equals cash plus the sum of units times marks. In the [two-asset example](testing.md), cash 946 plus two B units at 22 equals 990. Realized loss 12 plus unrealized gain 2 reconciles to a loss of 10. Costs are already included. |
| Risk | The DEMO risk budget is 1% of 1,000, or 10. A 10% stop on 20 risks 2 per unit, suggesting five units before costs. With 0.1% commission the request is 10 / (20 x 1.001 x 0.10), about 4.995 units. A gap can lose more. |
| Analytics | Divide equity by its running peak and subtract one. A fall from 120 to 90 is a 25% drawdown. Explain observation frequency, benchmark and the zero-variance case before quoting Sharpe. |
| API | FastAPI validates requests, resolves data IDs and returns HTTP 202. A lock protects job records while a worker simulates. Acceptance does not guarantee success. |
| React | Distinguish the editable draft from the completed run. TanStack Query polls the run ID. Charts and exports use the resolved run. A 0.1% input becomes 0.001 exactly once. |
| Optimization | A bounded grid evaluates combinations. A seeded search samples candidates reproducibly. Compare neighboring scores to spot fragile winners. |
| Validation | Fit on earlier observations, freeze the choice and evaluate later windows. Block bootstrap samples preserve some local dependence. Cost stress asks whether turnover consumes the apparent advantage. |
| Portfolio research | Compare dated returns on matched observations. Inspect concentrations, shared cash and stale marks before interpreting correlation or diversification. |
| Performance | Copying every history prefix has quadratic total cost. Extracting the last w values costs O(nw) for n decisions. Check parity before timing. Separate cold compilation and process startup from steady-state execution. |
| Testing | A hand ledger catches shared mistakes. Unit tests check formulas, mocked providers check boundaries, API tests check transport and Chrome checks actual downloads. See the [test map](testing.md). |
| Distribution | A Dockerfile builds an image with code and dependencies. A container runs that image with its own filesystem and network context. Compose connects services by name. A volume persists files independently of a container. This API stores runs in RAM, so export them. |

## How a change reaches a release

A push or pull request triggers the [workflow](../.github/workflows/ci.yml). Each job gets a separate Linux runner. Steps inside a job share its checkout. Python constraints and the npm lockfile guide installation. Caches save downloads. A cache hit cannot replace installation or tests.

The Python job checks dependencies, lint, tests and packaging. The frontend job checks components, types and bundling. Compose builds both images, waits for the backend health probe, then runs the browser script against the published loopback ports. The script fails if the ledger, exports or replay disagree. Cleanup runs even after failure. No job deploys a service.

A commit identifies the source. An annotated tag gives that commit a version name. A GitHub Release adds notes and optional downloads. Under semantic versioning, 1.0.1 fixes a compatible bug, 1.1.0 adds a compatible feature and 2.0.0 signals a breaking public contract change. Preserve old run inputs and engine versions because even a corrected bug can change an old result.

## Interview practice

- **Quantitative finance** — Why check the timestamp when the next open equals the signal close? How would a gap affect stop-based sizing? What makes a Sharpe ratio undefined?
- **Python** — When would a generator save memory? Why can a spawned worker be slower than a loop? How do you prove that a wheel imports away from the checkout?
- **Backend** — What can race when cancellation and completion coincide? Why return 202? What would happen to in-memory IDs if you started multiple API workers?
- **Architecture** — Why keep the execution model out of React? What belongs in a configuration versus a full report? Why can a browser reach localhost but fail to resolve the Compose service name?
- **Research** — How can selecting windows on the holdout leak information? Why resample blocks? What can stale marks do to measured volatility?
- **Performance** — How would you distinguish a faster algorithm from a warm cache? Which allocations does parent-process tracing miss? Why retain a simple reference implementation?

**Exercise.** Set fixed fees to zero in the two-asset fixture. Predict cash, equity and both P&L contributions before replaying. Three fills each save one dollar. Cash should be 949, marked holdings 44 and equity 993. A contributes -10 and B contributes +3.
