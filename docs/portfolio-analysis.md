# Portfolio analysis and run comparison

Run a backtest, then drag the holdings slider to inspect end-of-bar units and allocations. Asset contributions and correlations cover the full run. Cash weight is cash divided by equity. Invested concentration is the sum of squared weights after dividing asset weights by exposure. For 80 cash plus holdings worth 12 and 8, cash is 80% and concentration is 0.6² + 0.4² = 0.52. All cash makes invested concentration undefined. This index measures allocation concentration and ignores correlated risk.

Pearson correlation is covariance divided by the product of standard deviations. Identical nonconstant returns have correlation 1. Compare only close returns whose two endpoints match. Each cell shows its sample count. Constant series and pairs with fewer than three matched intervals show a dash. Small samples can be misleading. Different cells can use different intervals. Verify adjustment policies and calendars before interpreting them.

Comparison accepts two to four completed session runs. Match timestamps for overlays and currency for equity. Different snapshots, risk budgets, capital, cost models, annualization, benchmarks or versions can explain apparent differences. Dollar costs include commissions and adverse price changes. HTML report downloads embed charts, assumptions, strategy and data identity, configuration, statistics and fills for offline reading. Keep the original datasets and source revision separately.

## Additional rules

EMA trend buys above the moving average and targets flat otherwise. At window three, closes 10, 11, 12 seed 11. The next close of 9 updates the EMA to 11 + 2/(3+1) × (9−11) = 10, so the strategy requests flat. RSI reversion uses Wilder smoothing and buys at or below the lower threshold, exiting at or above recovery. With window two, 10, 9, 8 gives zero RSI. A rise to 10 changes average gain and loss to 1 and 0.5 for RSI 66.67. Both rules wait for warm-up and act no earlier than the next open.

## Optional participation stress

The impact coefficient defaults to zero. At each fill add an adverse price fraction equal to impact_rate × √(units / available volume), alongside slippage and half the quoted spread. With 25 units on a previous volume of 100 and 2% impact at full volume, base 100 becomes 101 to buy or 99 to sell. Sizing and exposure reserve impact at the maximum participation cap. This conservative budget can leave idle cash. The portfolio never uses the current bar's final volume at its open. This is an uncalibrated cost scenario for studying sensitivity to trade size. Candle data cannot identify actual market impact or available liquidity.
