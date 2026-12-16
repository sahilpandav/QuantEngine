# Parameter search

[Validation on later bars](#validation-on-later-bars) | [Portfolio research in Python](#portfolio-research-in-python) | [Portfolio analysis and run comparison](#portfolio-analysis-and-run-comparison)

Open Optimization after starting the local [workspace](../README.md). Start with fictional SYNTH. Set the training dates under Base simulation and reserve a later period before looking at results. Enter explicit comma-separated candidates. A single value fixes that parameter. Unspecified API ranges retain the base configuration. Rates in lists are fractions, so 0.01 means 1%. The regular commission and risk controls show percentages.

Two short windows [2, 3] and three long windows [5, 8, 10] generate six portfolio runs. Grid requires the entire product to fit. Random draws distinct product indices with a local seed. Keep value order and software versions fixed to replay. The local ceiling is 128 trials and four processes. Use an importable main module and a main guard for Python multiprocessing. Runtime-only strategy registrations require one worker.

Each trial creates fresh strategies and a ledger, retains next-open execution, risk, adjustment and cost assumptions, and computes the [standard metrics](research.md#portfolio-research-in-python). A score maximizes one of Sharpe, Sortino, Calmar, CAGR or total return. Returns and CAGR use fractions. Undefined objectives, insufficient closed round trips or excessive peak-to-trough loss exclude a row. Ties favor smaller drawdown then lexicographic parameters. A 12% return with an 18% drawdown fails a 10% cap. A flat path can have zero return and undefined Sharpe. No eligible trials means no winner.

The heatmap shows the first varying parameter against combinations of the others. Look for broad stable areas. The scatter includes excluded points in gray. Use in backtest restores the submitted configuration and chosen parameters. Export JSON before restarting the server. POST /api/v1/optimization accepts config and search. Poll GET /api/v1/optimization/{id}, append /report for results or POST /cancel. Studies and backtests share queue, timeout and history capacity. Cancellation is cooperative between trials or batches.

Every additional hypothesis gives noise another chance to win. The best historical fit can reflect selection bias or overfitting. Screening and replay over the same dates remain in-sample. No model here predicts future performance.

# Validation on later bars

Choose Validation and set the whole study period. POST /api/v1/validation accepts the same config and search as [optimization](research.md) plus a plan. Poll and export as for optimization. For the 180 fictional SYNTH bars, the defaults train on 1–90 and test on 91–135, then train on 46–135 and test on 136–180. Expanding starts both training samples at 1. Holdout trains once and uses all remaining bars. Rolling and expanding count and discard any incomplete tail. Use identical timestamps across assets. The controls cap studies at 20 folds, 128 total training trials and 2,000 bootstrap paths.

Only the earlier slice enters each search. Fix the candidate set and objective before viewing later results. Only training filters affect selection. A fold with no eligible winner stops the study. The winning parameters remain frozen through each test and its stresses. Each test warms up independently with fresh initial cash, no carry, no exit charge on a marked open position and no return across the boundary. Choose enough bars for warm-up and fills. Chaining +10% then −10% gives 1.10 × 0.90 − 1 = −1%. The linked curve is an index of separate experiments. A continuously traded ledger would also need turnover and boundary fills. Stability counts adjacent changes in the full parameter tuple. Positive fraction counts strictly profitable folds divided by all folds.

Scenarios add basis points to commission and slippage separately, then both together with one additional bar of delay. Ten basis points adds 0.001 × 30 = 0.03 on a one-unit purchase at 30. Fill sizes and rejections can change. Regimes describe the arithmetic mean test return grouped by the sign of that same interval's first-asset close change. Missing groups are undefined. Never use those contemporaneous labels for trading.

The Monte Carlo experiment samples circular blocks of consecutive held-out portfolio returns with replacement, using the search seed. Concatenate, truncate to the original return count and compound each path. A block of one assumes independence. Larger blocks retain some serial dependence but join unrelated observations, including across fold boundaries. The histogram, share below zero and 5th, median and 95th percentiles describe this conditional resampling model. They omit uncertainty from model selection and unseen regimes. No confidence level for a true edge is implied.

Changing a decision using future prices is look-ahead. Even normalization on a later test set leaks information. Repeatedly tuning against a holdout turns it into training data (data snooping). Many trials increase false discoveries, even when each individual test seems significant. A changing return distribution violates stationarity. Today's surviving assets can hide losses from delistings, so document missing point-in-time membership. Preserve original inputs, code, split, cost rules and seeds to reproduce a result.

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

# Portfolio analysis and run comparison

Run a backtest, then drag the holdings slider to inspect end-of-bar units and allocations. Asset contributions and correlations cover the full run. Cash weight is cash divided by equity. Invested concentration is the sum of squared weights after dividing asset weights by exposure. For 80 cash plus holdings worth 12 and 8, cash is 80% and concentration is 0.6² + 0.4² = 0.52. All cash makes invested concentration undefined. This index measures allocation concentration and ignores correlated risk.

Pearson correlation is covariance divided by the product of standard deviations. Identical nonconstant returns have correlation 1. Compare only close returns whose two endpoints match. Each cell shows its sample count. Constant series and pairs with fewer than three matched intervals show a dash. Small samples can be misleading. Different cells can use different intervals. Verify adjustment policies and calendars before interpreting them.

Comparison accepts two to four completed session runs. Match timestamps for overlays and currency for equity. Different snapshots, risk budgets, capital, cost models, annualization, benchmarks or versions can explain apparent differences. Dollar costs include commissions and adverse price changes. HTML report downloads embed charts, assumptions, strategy and data identity, configuration, statistics and fills for offline reading. Keep the original datasets and source revision separately.

## Additional rules

EMA trend buys above the moving average and targets flat otherwise. At window three, closes 10, 11, 12 seed 11. The next close of 9 updates the EMA to 11 + 2/(3+1) × (9−11) = 10, so the strategy requests flat. RSI reversion uses Wilder smoothing and buys at or below the lower threshold, exiting at or above recovery. With window two, 10, 9, 8 gives zero RSI. A rise to 10 changes average gain and loss to 1 and 0.5 for RSI 66.67. Both rules wait for warm-up and act no earlier than the next open.

## Optional participation stress

The impact coefficient defaults to zero. At each fill add an adverse price fraction equal to impact_rate × √(units / available volume), alongside slippage and half the quoted spread. With 25 units on a previous volume of 100 and 2% impact at full volume, base 100 becomes 101 to buy or 99 to sell. Sizing and exposure reserve impact at the maximum participation cap. This conservative budget can leave idle cash. The portfolio never uses the current bar's final volume at its open. This is an uncalibrated cost scenario for studying sensitivity to trade size. Candle data cannot identify actual market impact or available liquidity.
