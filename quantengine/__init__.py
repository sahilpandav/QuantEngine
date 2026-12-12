"""Core quantitative research calculations."""

from quantengine.returns import arithmetic_returns, cumulative_returns, log_returns
from quantengine.statistics import mean, standard_deviation, variance
from quantengine.data import Candle, IntervalGap, find_interval_gaps, load_ohlcv_csv
from quantengine.binance import fetch_binance_history, fetch_binance_klines
from quantengine.cache import cached_binance_history
from quantengine.indicators import breakout_signal, moving_average_signal, simple_moving_average
from quantengine.backtest import (BacktestResult, PortfolioSnapshot, Trade,
                                 TradeSummary, backtest_long_flat, summarize_trades)
from quantengine.performance import drawdown_series, maximum_drawdown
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
    "cumulative_returns",
    "log_returns",
    "mean",
    "standard_deviation",
    "variance",
    "Candle",
    "IntervalGap",
    "find_interval_gaps",
    "load_ohlcv_csv",
    "fetch_binance_klines",
    "fetch_binance_history",
    "cached_binance_history",
    "simple_moving_average",
    "moving_average_signal",
    "breakout_signal",
    "Trade",
    "PortfolioSnapshot",
    "BacktestResult",
    "TradeSummary",
    "backtest_long_flat",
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
