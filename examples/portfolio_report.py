"""Offline example using the fictional daily candles shipped with QuantEngine."""

from pathlib import Path

from quantengine import (
    ExecutionConfig, RiskConfig, analyze_portfolio, buy_and_hold_benchmark,
    create_strategy, load_ohlcv_csv, run_portfolio_backtest,
)


def main() -> None:
    candles = load_ohlcv_csv(Path(__file__).with_name("sample_prices.csv"))
    strategy = create_strategy("moving_average_crossover", short_window=2, long_window=3)
    limits = RiskConfig(sizing="risk", risk_per_trade=0.01, stop_loss=0.10,
                        max_position_fraction=0.25, max_drawdown=0.15)
    run = run_portfolio_backtest(
        {"DEMO": candles}, {"DEMO": strategy}, initial_cash=1000,
        risk=limits, execution=ExecutionConfig(commission_rate=0.001),
    )
    comparison = buy_and_hold_benchmark(run, "DEMO", candles)
    report = analyze_portfolio(run, periods_per_year=365, benchmark=comparison)
    print(report.to_json())


if __name__ == "__main__":
    main()
