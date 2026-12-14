"""Core quantitative research calculations."""

from quantengine.returns import arithmetic_returns, compound_value, cumulative_returns, log_returns
from quantengine.statistics import (correlation, covariance, mean, median,
                                    standard_deviation, variance)
from quantengine.time_series import (exponentially_weighted_mean,
                                     exponentially_weighted_variance, rolling_mean,
                                     rolling_standard_deviation, rolling_z_scores,
                                     z_scores)
from quantengine.annualization import (annualized_arithmetic_return,
                                       annualized_geometric_return, annualized_volatility)
from quantengine.probability import expected_value, normal_cdf, normal_pdf
from quantengine.regression import LinearRegressionResult, linear_regression
from quantengine.data import Candle, IntervalGap, find_interval_gaps, load_ohlcv_csv
from quantengine.binance import fetch_binance_history, fetch_binance_klines
from quantengine.cache import cached_binance_history
from quantengine.indicators import (BollingerBands, DonchianChannels, MACD,
                                    average_true_range, bollinger_bands,
                                    breakout_signal, donchian_channels,
                                    exponential_moving_average,
                                    moving_average_convergence_divergence,
                                    moving_average_signal, rate_of_change,
                                    relative_strength_index, rolling_volatility,
                                    rolling_z_score, simple_moving_average)
from quantengine.backtest import (BacktestResult, PortfolioSnapshot, Trade,
                                 TradeSummary, backtest_long_flat, summarize_trades)
from quantengine.vectorized_backtest import (VectorizedBacktestResult,
                                             backtest_long_flat_vectorized)
from quantengine.event_backtest import (EventBacktestResult, HistoricalDataHandler,
                                       StrategyHandler, run_event_backtest)
from quantengine.events import FillEvent, MarketEvent, OrderEvent, SignalEvent
from quantengine.strategies import (BuyAndHold, MeanReversion, Momentum,
                                    MovingAverageCrossover, ParameterSpec,
                                    PriceBreakout, RegisteredStrategy,
                                    StrategyMetadata, TrendFollowing,
                                    VolatilityBreakout, create_strategy,
                                    list_strategies, register_strategy)
from quantengine.orders import (ExecutionConfig, ExecutionFill,
                                ExecutionSimulator, Order, OrderManager)
from quantengine.portfolio import (ClosedPosition, Portfolio,
                                   PortfolioSnapshot as MultiAssetSnapshot,
                                   Position)
from quantengine.portfolio_backtest import (PortfolioBacktestResult,
                                            run_portfolio_backtest)
from quantengine.performance import drawdown_series, maximum_drawdown
from quantengine.risk import RiskConfig, RiskDecision, RiskManager
from quantengine.analytics import PerformanceReport, analyze_portfolio
from quantengine.benchmarks import Benchmark, buy_and_hold_benchmark
from quantengine.trade_metrics import TradeMetrics
from quantengine.providers import (BinanceHistoryProvider, BinanceRecentProvider,
                                   CsvProvider, MarketDataProvider, ParquetProvider,
                                   ProviderRequest, YahooDailyProvider)
from quantengine.dataset import DatasetSummary, summarize_candles
from quantengine.storage import load_parquet, save_parquet
from quantengine.yahoo import CorporateAction, YahooDailyData, fetch_yahoo_daily
from quantengine.yahoo_cache import cached_yahoo_daily
from quantengine.resampling import resample_fixed
from quantengine.calendar_quality import SessionCoverage, inspect_daily_sessions

__all__ = [
    "arithmetic_returns",
    "compound_value",
    "cumulative_returns",
    "log_returns",
    "correlation",
    "covariance",
    "mean",
    "median",
    "standard_deviation",
    "variance",
    "rolling_mean",
    "rolling_standard_deviation",
    "rolling_z_scores",
    "z_scores",
    "exponentially_weighted_mean",
    "exponentially_weighted_variance",
    "annualized_arithmetic_return",
    "annualized_geometric_return",
    "annualized_volatility",
    "expected_value",
    "normal_pdf",
    "normal_cdf",
    "LinearRegressionResult",
    "linear_regression",
    "Candle",
    "IntervalGap",
    "find_interval_gaps",
    "load_ohlcv_csv",
    "fetch_binance_klines",
    "fetch_binance_history",
    "cached_binance_history",
    "simple_moving_average",
    "exponential_moving_average",
    "relative_strength_index",
    "average_true_range",
    "bollinger_bands",
    "moving_average_convergence_divergence",
    "rolling_volatility",
    "rolling_z_score",
    "rate_of_change",
    "donchian_channels",
    "BollingerBands",
    "MACD",
    "DonchianChannels",
    "moving_average_signal",
    "breakout_signal",
    "Trade",
    "PortfolioSnapshot",
    "BacktestResult",
    "TradeSummary",
    "backtest_long_flat",
    "VectorizedBacktestResult",
    "backtest_long_flat_vectorized",
    "MarketEvent", "SignalEvent", "OrderEvent", "FillEvent",
    "HistoricalDataHandler", "StrategyHandler", "EventBacktestResult",
    "run_event_backtest",
    "ParameterSpec", "StrategyMetadata", "RegisteredStrategy",
    "BuyAndHold", "MovingAverageCrossover", "TrendFollowing",
    "MeanReversion", "Momentum", "PriceBreakout", "VolatilityBreakout",
    "register_strategy", "list_strategies", "create_strategy",
    "Order", "OrderManager", "ExecutionConfig", "ExecutionFill",
    "ExecutionSimulator",
    "Position", "ClosedPosition", "Portfolio", "MultiAssetSnapshot",
    "PortfolioBacktestResult", "run_portfolio_backtest",
    "RiskConfig", "RiskDecision", "RiskManager",
    "Benchmark", "buy_and_hold_benchmark", "PerformanceReport", "TradeMetrics",
    "analyze_portfolio",
    "summarize_trades",
    "drawdown_series",
    "maximum_drawdown",
    "MarketDataProvider",
    "CsvProvider",
    "ParquetProvider",
    "YahooDailyProvider",
    "BinanceRecentProvider",
    "BinanceHistoryProvider",
    "ProviderRequest",
    "DatasetSummary",
    "summarize_candles",
    "load_parquet", "save_parquet", "CorporateAction", "YahooDailyData",
    "fetch_yahoo_daily", "cached_yahoo_daily", "resample_fixed",
    "SessionCoverage", "inspect_daily_sessions",
]
