# Checking a backtest from prices to report

[From a strategy signal to a dashboard result](#from-a-strategy-signal-to-a-dashboard-result)

Start with a ledger you can calculate on paper. If two parts of a system share a
pricing mistake, they can agree perfectly with each other. The expected numbers
below come directly from five fictional daily bars.

## Reproduce the checks

From the repository root in PowerShell, use Python 3.12+, Node 24 and Chrome.
For a fresh checkout, create the environment and install dependencies once.
Installation needs package access. The checks use local data and mocked providers.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --editable ".[api,dev]"
npm --prefix frontend ci
```

The optional `performance` extra enables the Numba parity test. Without it,
unittest reports that test as skipped. Run the checks from the repository root.

```powershell
$env:Path = "$PWD\.venv\Scripts;$env:Path"
python scripts/smoke_package.py
python -m unittest discover -s tests -v
ruff check backend quantengine examples scripts tests
python -m pip check
npm --prefix frontend test
npm --prefix frontend run build
npm --prefix frontend run smoke
```

Leave loopback ports 8000 and 5173 free. The browser test starts FastAPI and
Vite, opens headless Chrome and shuts down its own servers. Set
`$env:QE_BROWSER = "msedge"` to select an installed Edge browser. The first
load may take longer while Vite prepares dependencies. The browser test
exercises the local Vite proxy. The build command separately checks TypeScript
and creates a production bundle.

To isolate the ledger and transport checks, run

```powershell
python -m unittest -v tests.test_order_validation tests.test_portfolio_regression tests.test_api.ResearchApiTests.test_uploaded_stop_gap_report_and_replay
```

## Work the example by hand

Upload [A](../tests/fixtures/stop_gap.csv) and [B](../tests/fixtures/open_holding.csv)
as daily CSVs with those symbols. Choose A, add B, select Buy And Hold and use
1,000 USD initial capital. Set fixed units to 2, stop loss to 10%, commission
to 0%, fixed fee to 1 and slip per unit to 0.50. Keep spread, impact, percentage
slippage and extra delay at zero. Participation is 100% of the prior completed
bar's volume. The uploaded prices have unknown adjustment status. No corporate
actions are applied. The benchmark is zero-yield cash, the risk-free rate is
zero and the frequency is 365 observations per year. Two return observations
are too few to interpret an annualized result.

| UTC close | What happened | Cash | Holdings | Equity | Realized P&L | Unrealized P&L |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Jan 1 | Both strategies signal entry | 1,000 | 0 | 1,000 | 0 | 0 |
| Jan 2 | Both buys fill at the open. A closes at 8 and triggers its stop. B closes at 22. | 936 | 60 | 996 | 0 | −4 |
| Jan 3 | A sells after a gap. B has no new bar. | 946 | 44 | 990 | −12 | +2 |

For quantity *q*, opening price *p*, adverse slippage per unit *s* and flat
fee *f*, a buy consumes *q(p + s) + f*. A sale brings in *q(p − s) − f*.

1. Buy A for 2 × 10.50 + 1 = 22 and B for 2 × 20.50 + 1 = 42.
   Remaining cash is 1,000 − 64 = 936. The closes value the holdings at
   2 × 8 + 2 × 22 = 60.
2. A's stop threshold is 10.50 × 0.90 = 9.45. The 8 close triggers a market
   order. The next open is 6, so the sale brings in 2 × 5.50 − 1 = 10.
   The realized loss is 10 − 22 = −12.
3. Carry B's last mark forward for valuation and flag it as stale. B still
   has exactly two candles. Its open gain is 44 − 42 = 2. Only A has a
   completed round trip.

### Independent checks

Equity equals cash plus marked holdings, 946 + 44 = 990.
The change from starting cash equals realized plus unrealized P&L,
−12 + 2 = −10. Total return is 990 / 1,000 − 1 = −1%. Maximum drawdown is
1% from the initial peak. Three fees and six units of slippage cost 3 + 3 = 6.
Those costs already reduced the cash flows. Deducting them again would give 984.

Filter fills by `sell` and download the fills CSV. Expect one sale for A,
dated January 3, with base price 6, fill price 5.50 and fee 1. **Report JSON**
still contains all three fills, including the two buys. Check
`result.equity[2].stale_marks` for B. There is only one matched return interval,
so the cross-asset correlation is undefined and appears as JSON `null`.

## Where each check belongs

| Boundary | What a failure can reveal | Starting points |
| --- | --- | --- |
| Providers and data | Empty or malformed rows, duplicates, missing intervals, changed snapshots, calendar or adjustment mistakes | [CSV](../tests/test_data.py), [providers](../tests/test_providers.py), [market data](../tests/test_market_data.py), [fingerprints](../tests/test_dataset.py) |
| Math and indicators | Wrong compounding, variance convention, warm-up, rolling window or use of future values | [returns](../tests/test_returns.py), [math](../tests/test_math.py), [indicators](../tests/test_indicators_extended.py) |
| Signals and execution | Same-close fills, invalid parameters, bad order transitions, slippage and commission errors | [strategies](../tests/test_strategies.py), [events](../tests/test_events.py), [orders](../tests/test_orders.py), [fill validation](../tests/test_order_validation.py) |
| Risk and ledger | Capital, position sizing, gap, partial sale, stale mark, zero volume and open-position errors | [risk](../tests/test_risk.py), [portfolio regression](../tests/test_portfolio_regression.py), [accounting](../tests/test_portfolio.py) |
| Analytics and research | Incorrect benchmarks, zero volatility, undefined ratios, selection leakage or inconsistent trial order | [analytics](../tests/test_analytics.py), [optimization](../tests/test_optimization.py), [validation](../tests/test_validation.py) |
| Faster calculations | A faster path changes a value or mutates inputs | [vectorized runner](../tests/test_vectorized_backtest.py), [drawdown and rolling calculations](../tests/test_acceleration.py) |
| API and browser | Bad configuration, queue limits, cancellation, report serialization, percentage conversion, downloads or replay | [API](../tests/test_api.py), [settings](../frontend/src/config.test.tsx), [research](../frontend/src/research.test.tsx), [browser](../frontend/smoke.mjs) |

When a number changes, find the first differing timestamp. Check the signal
and eligible open, then the fill quantity, price, fee and remaining cash.
Check the mark and stale flag before investigating returns. If the engine
agrees with the ledger, compare the API result, rendered value and download.
Replay compares the financial result because IDs and creation times change.

## Precision exercise

A separate regression scales A's prices up by 10¹³
and trades 3 × 10⁻¹³ units with no costs. A sale of 10⁻¹³ units at 6 × 10¹³
leaves a holding worth 12. An absolute cutoff of 10⁻¹² would erase it.
The engine compares the sold and held quantities using relative tolerance.
This still uses floating point and assumes fractional units. There is no
exchange lot-size model. Try doubling the available sale volume and work out
which parts of P&L change before rerunning the calculation.

For the opposite error, sell one unit in ten pieces of 0.1. Adding those
fills to an order and subtracting them from a holding can leave slightly
different balances in binary arithmetic. Each partial fill can introduce
rounding. When both the last fill and the remaining holding match the order
remainder within that rounding allowance, the simulator prices the remaining
holding. The last quantity can differ from the theoretical volume cap by
floating-point roundoff. The impact calculation caps participation at the
configured rate.

For a longer worked example see the [dashboard walkthrough](testing.md#from-a-strategy-signal-to-a-dashboard-result).
These checks establish behavior on controlled inputs. They cannot establish
live liquidity, provider availability, profitability or deployment readiness.

# From a strategy signal to a dashboard result

Run the [API and workspace](../README.md#research-workspace). The two bundled datasets are
fictional. SYNTH is a 180-day random walk in cents generated with seed 42 for chart
practice. DEMO contains eight hand-checkable daily bars. Neither measures a trading edge.

## Reproduce the example

1. In **Backtesting**, choose DEMO and leave both dates blank. Choose Moving Average
   Crossover with short window 2 and long window 3.
2. Set capital to 1,000 USD and commission to **0.1** in the percent box. Choose
   Buy & hold on DEMO. Leave spread, slippage, fixed costs and extra delay at zero.
3. In **Position sizing & risk**, select Risk per trade. Use 1% risk, 10% stop,
   25% per asset and 15% maximum drawdown. Keep 100% participation.
4. Use 365 bars per year, 0% annual risk-free rate and 95% VaR confidence.
   Run the backtest. Compare the equity and candle tabs with the two fills below.
5. Export the draft, reset, import the JSON and run again. The run IDs should differ
   and the ledger should agree. **Run config** exports the displayed result's settings,
   even if you have edited the draft. **Report JSON** includes candles, settings,
   metrics, orders, risk events, snapshots and fills. The disk icon stores one draft
   in this browser. The folder icon restores it.

## What happens in the code

| Step | Code to read | Reason for this boundary |
| --- | --- | --- |
| Discover | [api.ts](../frontend/src/api.ts) and [App.tsx](../frontend/src/App.tsx) | TanStack Query caches datasets, strategy metadata and run summaries. A shared query key lets components reuse responses. |
| Configure | [Settings.tsx](../frontend/src/Settings.tsx) and [config.ts](../frontend/src/config.ts) | React keeps the draft. Strategy metadata determines visible inputs. Zod validates imported JSON and the submitted form. Percentage boxes divide by 100 once. |
| Admit | [main.py](../backend/main.py), [schemas.py](../backend/schemas.py) and [datasets.py](../backend/datasets.py) | FastAPI parses a typed request. Pydantic and engine constructors reject invalid combinations. The catalog resolves IDs, checks bounds and slices observations by inclusive UTC dates. |
| Schedule | [jobs.py](../backend/jobs.py) | A lock protects the queue and run records. A single worker creates a fresh strategy per symbol. HTTP 202 returns a run ID while that worker processes the portfolio. |
| Simulate | [portfolio_backtest.py](../quantengine/portfolio_backtest.py) | At each timestamp, process eligible sells then buys at the open, mark the close, evaluate risk and strategies, then queue later orders. An observer reports processed timestamps and checks cancellation. |
| Measure | [analytics.py](../quantengine/analytics.py) and [trade_metrics.py](../quantengine/trade_metrics.py) | The engine calculates returns and risk from dated snapshots and trades from fills. Only completed runs expose a report. |
| Display | [Workspace.tsx](../frontend/src/Workspace.tsx), [Results.tsx](../frontend/src/Results.tsx) and [Chart.tsx](../frontend/src/Chart.tsx) | Poll status by run ID, fetch the immutable report and render its numbers. Lightweight Charts places entry and exit arrows at actual simulated fill timestamps. |

The worker keeps the event loop responsive. Python threads still share a process,
memory and interpreter resources. This design targets one local researcher. A
heavy computation can outlast the cooperative timeout between checks. A public
service would need user isolation, durable storage and stronger workload controls.

## Check the numbers by hand

On January 4, the last three closes are 10, 10 and 20. The two-bar mean is
15 and the three-bar mean is 13.3333. The short mean is higher, so the target
becomes long. Those means only exist after the close. January 5 opens at 20,
which is the first eligible price. The market order has no additional delay.

Let E be equity, r the planned risk fraction, s the stop fraction, P the
signal price and f the commission rate. With no spread or fixed costs,
the requested fractional quantity is E × r / (P × (1 + f) × s). The cash,
concentration, exposure and volume limits can reduce this quantity.

| Calculation | Value |
| --- | ---: |
| Planned loss budget, 1,000 × 0.01 | 10.000000 |
| Units, 10 / (20 × 1.001 × 0.10) | 4.995005 |
| Purchase value, units × 20 | 99.900100 |
| Entry commission, purchase value × 0.001 | 0.099900 |
| Remaining cash | 900.000000 |
| Peak equity at the January 5 close, 900 + units × 30 | 1,049.850150 |
| Sale proceeds net of commission, units × 10 × 0.999 | 49.900100 |
| Final equity, cash + sale proceeds | 949.900100 |

A close of 10 on January 7 is already below the 18 stop threshold.
The sale executes at the January 8 open of 10. The ledger records two
fills and one closed trade. The 10 planned loss became a 50.099900 loss.
Close-triggered stops cannot guarantee execution at their threshold.

Total return is final equity divided by initial equity minus one, or
**−5.00999%**. Maximum drawdown is the largest fraction lost from any
prior peak, here 1 − 949.900100 / 1,049.850150 = **9.52041%**.
The benchmark buys after the first close with the same execution costs and
marks its still-open position to the final close. Its approximately 999.001
final value excludes a hypothetical exit commission. The portfolio and
benchmark can invest different amounts. The difference in outcomes reflects
both timing and exposure.

## Read the limits before interpreting a run

- Use one quote currency and compatible price adjustments. No FX conversion,
  dividend credits, split position adjustments, leverage or shorting occur.
- A candle cannot show exchange queue depth. The volume cap uses the previous
  completed candle. Gaps, delayed orders or cash constraints can prevent a fill.
  Inspect orders and risk decisions when a signal produces no trade.
- Each strategy starts cold at the selected start date. Insufficient warm-up
  can produce zero fills. Multiple assets share cash and one strategy definition.
  They have independent state. The first asset supplies the optional buy-and-hold
  comparison, which requires strict timestamp alignment and a filled entry.
- Annualization uses the configured observations per year. The default is 252
  for Yahoo daily, 365 for other daily bars and continuous-market counts for
  intraday bars. Change it for your calendar. Check stale marks and gaps.
  Seven returns are far too few to infer a stable Sharpe ratio or tail risk.
  See [the analytics formulas](research.md#portfolio-research-in-python) for metric conventions.
- The history and uploaded data live in one API process. Export before restarting.
  Restore the same full datasets to reuse IDs. A report contains the selected slice,
  which may be shorter than the source. Preserve the original data and code revision.

## Interview practice

- **Backend** — Why can a valid HTTP 202 become a failed job? What does the lock
  protect? Why does a background thread help responsiveness without guaranteeing faster math?
- **Frontend** — Which state belongs to the form and which belongs to the query cache?
  How would you catch a double conversion of 0.1%? Why key reports by run ID?
- **Research** — Why does a stop at 18 allow a fill at 10? Why can one buy create
  positive unrealized P&L and zero completed trades? Why are drawdown and loss different?

**Exercise.** Run DEMO again with zero commission. Predict the trade quantity,
cash after entry and final equity before clicking Run. Check your values against
the exported fills and equity CSV. Then increase delay by one bar and inspect
the order log for the effect of a changed opening price.
