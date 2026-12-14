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
  See [the analytics formulas](portfolio-research.md) for metric conventions.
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
