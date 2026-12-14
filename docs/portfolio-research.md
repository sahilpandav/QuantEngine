# Portfolio research in Python

Run `python examples/portfolio_report.py` from an installed checkout. The example uses
eight fictional daily candles. To follow a trade in a debugger, put breakpoints in
`RiskManager.entry_size`, `ExecutionSimulator.process`, `Portfolio.apply_fill` and
`analyze_portfolio`. Inspect `run.risk_decisions`, `run.orders` and `run.fills`
to distinguish a blocked signal, a rejected order and an executed trade.

## Sizing a trade

Pass `risk=RiskConfig(...)` to `run_portfolio_backtest`. Each strategy receives
completed candles for one symbol. Supply a separate instance for each symbol.
The runner creates a fresh risk manager for every simulation.

| Sizing method | Initial quantity before caps | Example |
| --- | --- | --- |
| `cash` | (cash × allocation_fraction − fixed commission) / unit cost | 25% of 1,000 at 50 buys 5 units before costs |
| `fixed` | fixed_units | 8 units at 50 have 400 of exposure |
| `risk` | equity × risk_per_trade / (unit cost × stop_loss) | 10,000 × 1% / (50 × 5%) = 40 units before costs |
| `volatility` | equity × volatility_target / (price × sample volatility) | 1% target and 2% volatility imply a 50% weight |

Unit cost includes adverse spread, slippage and proportional commission. Fixed
fees reduce the budget separately. Risk sizing also caps total entry basis,
including the fixed fee, at equity × risk_per_trade / stop_loss. The projected
risk excludes future sale fees, gaps and execution delays. Volatility uses
`volatility_window` completed simple returns, requiring one extra close. Zero
dispersion or insufficient data blocks that entry. Targets use the same period
as the returns. This single-asset estimate ignores correlations.

The default cash fraction is 1 / symbol count for cash sizing and 1 for the
other methods. An explicit `allocation_fraction` caps spending under every
method. Caps on position weight, total exposure and position count apply
at entry. With portfolio equity E, existing marked value V, cap w, price P,
fixed fee F and per-unit friction D, the largest additional quantity is
`(w × (E − F) − V) / (P + w × D)`. This follows from
`V + qP ≤ w × (E − F − qD)`. Use the symbol's V for concentration and the
sum of all positions for exposure. Negative capacity means no new purchase.

At the next eligible open, sells precede buys and symbols break ties. The
simulator uses previous completed volume as a liquidity proxy. Each proposed
buy fill faces the updated portfolio limits. An oversized fill is rejected.
Prices can move weights above the caps while a position is held. There is
no leverage, shorting or automatic rebalancing.

## Exits and losses

- A close at or below average fill price × (1 − stop_loss) or at or above
  average fill price × (1 + take_profit) requests a market sale. A triggered
  exit takes priority until flat. An unfilled remainder expires at the end.
- A drawdown at least `max_drawdown` from the highest observed closing equity
  blocks buys until recovery. A loss at least `daily_loss_limit` from the last
  close of the previous observed UTC day blocks buys through that UTC day.
  The initial reference is starting cash. Checks use opens, costs of fills
  and completed closes. Existing holdings can continue to lose value.
- Missing bars generate no new signals. An absent asset retains its last mark.
  The report counts snapshots containing any stale mark. No intrabar order path
  or actual available quantity can be inferred from OHLCV.

In the example the 2/3 SMA signal at the fourth close of 20 leads to a purchase
at the following open of 20. The 1% risk budget and 10% stop allow a basis of
100. With 0.1% commission, quantity is 100 / 20.02 = 4.995005. The close of 10
later breaches the 18 threshold. The sale at the next 10 open yields 49.9001
after fees. Final equity is 900 + 49.9001 = 949.9001. The earlier peak was
1,049.85015, giving 9.5204% maximum drawdown. This example illustrates how a
large price move between observations can exceed a planned loss.

## Reading a report

`analyze_portfolio(run, periods_per_year=k, annual_risk_free_rate=R, confidence=c,
benchmark=...)` returns a `PerformanceReport`. Fractions use decimal units.
`report.to_json()` produces a JSON string with undefined values represented by
`null`. The first cash snapshot establishes the baseline. Empty runs raise.
A single snapshot has no return intervals. A zero ending equity represents
a total loss and further percentage returns from zero are undefined.

Choose k to match the observation clock, for example 365 for the continuous
daily sample. Verify the calendar and resolve gaps before annualizing.
An irregular union of timestamps may be unsuitable for these estimates.
All timestamps are interpreted as bar labels in UTC. Use consistently adjusted
prices. The engine applies no separate dividends, splits, external cash flows
or interest on uninvested cash. The annual risk-free assumption defaults to zero.

| Report fields | Definition and example |
| --- | --- |
| Returns, cumulative and total return | Interval return r = current equity / previous equity − 1. Cumulative uses the initial denominator, total uses the final cumulative value. 1,000 → 1,100 → 990 gives +10%, −10% and −1% overall. |
| Daily, monthly and yearly returns | Compound intervals by their ending UTC label. The same two moves in one month give −1% for that month. Boundary buckets may be partial. Empty buckets are omitted. |
| Annualized return and CAGR | Arithmetic mean(r) × k versus (final / initial) raised to 1 / elapsed years, minus 1. Elapsed years use 365.25 days. Two 10% half-year periods over exactly one year give 20% and 21%. Short histories can give extreme estimates. Overflowing CAGR is undefined. |
| Drawdowns and recovery | Signed series = equity / running peak − 1. Maximum and mean depths are positive magnitudes including zero-depth marks. For 100 → 80 → 90 → 100 they are 20% and 7.5%. Longest underwater run is two observations. Recovery from the first deepest trough takes two intervals. Absent or unfinished recovery is undefined. |
| Volatility and downside deviation | Sample standard deviation of r × √k. Downside is √(k × mean(min(r − f, 0)²)) across all intervals, where f = (1 + R)^(1/k) − 1. For ±10%, k=2 and R=0 these are 20% and 10%. |
| Historical VaR and expected shortfall | Sort losses −r from largest to smallest. VaR is the empirical c-quantile. Expected shortfall averages the worst (1 − c) × n observations with fractional boundary weight. For losses [20%, 10%, −20%, −25%] and c=62.5%, VaR is 10% and shortfall is (20% + 0.5 × 10%) / 1.5 = 16.67%. Gains can produce negative loss quantiles. |
| Sharpe, Sortino and Calmar | Divide k × mean(r − f) by annual volatility or downside deviation respectively. A 6% premium with 12% volatility and 8% downside gives 0.5 and 0.75. Calmar divides CAGR by maximum drawdown, e.g. 6% / 20% = 0.3. |
| Relative metrics | Active return = r − benchmark return b. Tracking error = sample deviation of active returns × √k. Information ratio = annual arithmetic active mean / tracking error, e.g. 4% / 8% = 0.5. Regress r − f on b − f. Beta is slope, alpha is intercept × k. If r = 2b, f=1% and k=4, beta is 2 and annual alpha is 4%. |

Use `benchmark="cash"` for zero returns or `"risk_free"` for f each period.
`buy_and_hold_benchmark(run, symbol, candles)` accepts an ETF or other asset.
It uses the same starting capital and execution settings with an unrestricted
buy-and-hold strategy. It raises if the close-sized entry fails to fill fully.
A custom `Benchmark(name, start, returns)` takes decimal returns keyed by
interval-end timestamps. Start and every endpoint must match exactly. Supply
comparable price adjustments and costs. Benchmark total return compounds b.
For +5% then −5%, total return is −0.25%. A constant benchmark has no regression
slope. Undefined ratios and sample deviations with fewer than two intervals
are omitted numerically via `None`. Dispersion within 1e−15 is treated as
roundoff for volatility, tracking error and the benchmark regression.

## Trades and portfolio totals

A trade spans first entry to final exit for each symbol. Partial exits contribute
to the same trade. Payoffs are net of all fill costs. Durations are elapsed days.
Flat trades count in both rate denominators and break winning or losing streaks.

For completed outcomes +16, +6 and −14, two wins and one loss give rates of
2/3 and 1/3. The average and largest wins are 11 and 16. Both loss figures
are −14. Gross profit is 22, gross loss is −14, profit factor is 22/14 and
expectancy is 8/3 per trade. Longest win and loss streaks are two and one.
Three one-day trades average one day. With no trades, counts and sums are
zero and means and rates are undefined. Without losses profit factor is undefined.

Turnover divides all buy and sell notionals by mean snapshot equity, so 620
traded against mean equity of 1,000 gives 62%. A commission of 1 and adverse
price movement of 1 per unit on six single-unit fills give 6 commissions and
6 execution drag, totaling 12. Both are already reflected in equity.

Final equity equals cash plus marked holdings. Net profit subtracts starting
cash. Asset P&L sums signed fill cash flows and remaining market value,
including open trades. Buying two at 100 with a 1 fee and marking at 110
gives 19 profit and final equity of 1,019 from 1,000. Current exposure and
cash utilization both equal 220 / 1,019 in this unleveraged ledger. Average
exposure includes every snapshot, including the starting zero weight.
