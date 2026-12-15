# Checking a backtest from prices to report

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
| Providers and data | Empty or malformed rows, duplicates, missing intervals, changed snapshots, calendar or adjustment mistakes | [CSV](../tests/test_data.py), [providers](../tests/test_providers.py), [market data](../tests/test_market_data_phase2.py), [fingerprints](../tests/test_dataset.py) |
| Math and indicators | Wrong compounding, variance convention, warm-up, rolling window or use of future values | [returns](../tests/test_returns.py), [math](../tests/test_phase3_math.py), [indicators](../tests/test_phase4_indicators.py) |
| Signals and execution | Same-close fills, invalid parameters, bad order transitions, slippage and commission errors | [strategies](../tests/test_phase7_strategies.py), [events](../tests/test_phase6_events.py), [orders](../tests/test_phase8_orders.py), [fill validation](../tests/test_order_validation.py) |
| Risk and ledger | Capital, position sizing, gap, partial sale, stale mark, zero volume and open-position errors | [risk](../tests/test_risk.py), [portfolio regression](../tests/test_portfolio_regression.py), [accounting](../tests/test_phase9_portfolio.py) |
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

For a longer worked example see the [dashboard walkthrough](dashboard-walkthrough.md).
These checks establish behavior on controlled inputs. They cannot establish
live liquidity, provider availability, profitability or deployment readiness.
