"""Discoverable, causal long/flat strategies for completed candles."""

import math
from collections.abc import Callable
from dataclasses import dataclass
from typing import ClassVar, Literal

from quantengine.data import Candle
from quantengine.event_backtest import StrategyHandler


@dataclass(frozen=True)
class ParameterSpec:
    name: str
    kind: Literal["int", "float"]
    default: int | float
    minimum: float | None = None
    maximum: float | None = None
    description: str = ""

    def validate(self, value: object) -> int | float:
        if self.kind == "int":
            if type(value) is not int:
                raise ValueError(f"{self.name} must be an integer")
        elif type(value) not in (int, float):
            raise ValueError(f"{self.name} must be a number")
        if not math.isfinite(value):
            raise ValueError(f"{self.name} must be finite")
        if self.minimum is not None and value < self.minimum:
            raise ValueError(f"{self.name} must be >= {self.minimum}")
        if self.maximum is not None and value > self.maximum:
            raise ValueError(f"{self.name} must be <= {self.maximum}")
        return value


@dataclass(frozen=True)
class StrategyMetadata:
    name: str
    description: str
    required_indicators: tuple[str, ...]
    parameters: tuple[ParameterSpec, ...]


class RegisteredStrategy(StrategyHandler):
    """Base class with parameter validation and run-local candle history."""

    metadata: ClassVar[StrategyMetadata]

    def __init__(self, **parameters: int | float) -> None:
        specifications = {item.name: item for item in self.metadata.parameters}
        unknown = set(parameters) - set(specifications)
        if unknown:
            raise ValueError(f"unknown parameters: {', '.join(sorted(unknown))}")
        self.parameters = {
            name: spec.validate(parameters.get(name, spec.default))
            for name, spec in specifications.items()
        }
        self.validate_parameters()
        self.reset()

    def validate_parameters(self) -> None:
        """Check relationships among individually valid parameters."""

    def reset(self) -> None:
        self.history: list[Candle] = []

    def on_close(self, candle: Candle) -> int | None:
        self.history.append(candle)
        return self.decide()

    def decide(self) -> int | None:
        raise NotImplementedError

    def closes(self, window: int | None = None) -> list[float]:
        bars = self.history if window is None else self.history[-window:]
        return [item.close for item in bars]


class BuyAndHold(RegisteredStrategy):
    metadata = StrategyMetadata("buy_and_hold", "Buy after the first completed bar and hold.",
                                (), ())

    def decide(self) -> int | None:
        return 1 if len(self.history) == 1 else None


class MovingAverageCrossover(RegisteredStrategy):
    metadata = StrategyMetadata(
        "moving_average_crossover", "Long when the short SMA exceeds the long SMA.",
        ("SMA",), (ParameterSpec("short_window", "int", 5, 1),
                    ParameterSpec("long_window", "int", 20, 2)),
    )

    def validate_parameters(self) -> None:
        if self.parameters["short_window"] >= self.parameters["long_window"]:
            raise ValueError("short_window must be less than long_window")

    def decide(self) -> int | None:
        short = int(self.parameters["short_window"])
        long = int(self.parameters["long_window"])
        if len(self.history) < long:
            return None
        closes = self.closes(long)
        return int(math.fsum(closes[-short:]) / short > math.fsum(closes) / long)


class TrendFollowing(RegisteredStrategy):
    metadata = StrategyMetadata(
        "trend_following", "Long when close exceeds its trailing SMA.",
        ("SMA",), (ParameterSpec("window", "int", 20, 2),),
    )

    def decide(self) -> int | None:
        window = int(self.parameters["window"])
        if len(self.history) < window:
            return None
        closes = self.closes(window)
        return int(closes[-1] > math.fsum(closes) / window)


class MeanReversion(RegisteredStrategy):
    metadata = StrategyMetadata(
        "mean_reversion", "Buy a low rolling Z-score; exit after mean recovery.",
        ("rolling Z-score",),
        (ParameterSpec("window", "int", 20, 2),
         ParameterSpec("entry_z", "float", 1.0, 0.0),
         ParameterSpec("exit_z", "float", 0.0, 0.0)),
    )

    def decide(self) -> int | None:
        window = int(self.parameters["window"])
        if len(self.history) < window:
            return None
        values = self.closes(window)
        mean = math.fsum(values) / window
        deviation = math.sqrt(math.fsum((value - mean) ** 2 for value in values) / window)
        if deviation == 0:
            return None
        z = (values[-1] - mean) / deviation
        if z <= -self.parameters["entry_z"]:
            return 1
        if z >= self.parameters["exit_z"]:
            return 0
        return None


class Momentum(RegisteredStrategy):
    metadata = StrategyMetadata(
        "momentum", "Long when trailing fractional price change exceeds a threshold.",
        ("rate of change",),
        (ParameterSpec("lookback", "int", 20, 1),
         ParameterSpec("threshold", "float", 0.0)),
    )

    def decide(self) -> int | None:
        lookback = int(self.parameters["lookback"])
        if len(self.history) <= lookback:
            return None
        return int(self.history[-1].close / self.history[-1 - lookback].close - 1
                   > self.parameters["threshold"])


class PriceBreakout(RegisteredStrategy):
    metadata = StrategyMetadata(
        "price_breakout", "Buy above prior highs, exit below prior lows.",
        ("prior Donchian channel",), (ParameterSpec("lookback", "int", 20, 1),),
    )

    def decide(self) -> int | None:
        lookback = int(self.parameters["lookback"])
        if len(self.history) <= lookback:
            return None
        previous = self.history[-lookback - 1:-1]
        close = self.history[-1].close
        if close > max(item.high for item in previous):
            return 1
        if close < min(item.low for item in previous):
            return 0
        return None


class VolatilityBreakout(RegisteredStrategy):
    metadata = StrategyMetadata(
        "volatility_breakout", "Buy/exit beyond prior close plus/minus prior mean true range.",
        ("true range",),
        (ParameterSpec("window", "int", 14, 1),
         ParameterSpec("multiplier", "float", 1.0, 0.0)),
    )

    def decide(self) -> int | None:
        window = int(self.parameters["window"])
        if len(self.history) <= window:
            return None
        ranges = []
        for index in range(len(self.history) - window - 1, len(self.history) - 1):
            candle = self.history[index]
            prior_close = self.history[index - 1].close if index else candle.close
            ranges.append(max(candle.high - candle.low,
                              abs(candle.high - prior_close),
                              abs(candle.low - prior_close)))
        threshold = self.parameters["multiplier"] * math.fsum(ranges) / window
        prior_close = self.history[-2].close
        close = self.history[-1].close
        if close > prior_close + threshold:
            return 1
        if close < prior_close - threshold:
            return 0
        return None


class EmaTrend(RegisteredStrategy):
    metadata = StrategyMetadata(
        "ema_trend", "Long above the SMA-seeded exponential moving average.",
        ("EMA",), (ParameterSpec("window", "int", 20, 2),),
    )

    def reset(self) -> None:
        super().reset()
        self.average: float | None = None

    def decide(self) -> int | None:
        window = int(self.parameters["window"])
        if len(self.history) < window:
            return None
        close = self.history[-1].close
        if self.average is None:
            self.average = math.fsum(self.closes()) / window
        else:
            self.average += (2 / (window + 1)) * (close - self.average)
        return int(close > self.average)


class RsiReversion(RegisteredStrategy):
    metadata = StrategyMetadata(
        "rsi_reversion", "Buy at or below the lower Wilder RSI level and exit at recovery.",
        ("Wilder RSI",), (ParameterSpec("window", "int", 14, 2),
                          ParameterSpec("lower", "float", 30, 0, 100),
                          ParameterSpec("recovery", "float", 50, 0, 100)),
    )

    def validate_parameters(self) -> None:
        if self.parameters["lower"] >= self.parameters["recovery"]:
            raise ValueError("lower must be below recovery")

    def reset(self) -> None:
        super().reset()
        self.gain = self.loss = 0.0

    def decide(self) -> int | None:
        window = int(self.parameters["window"])
        if len(self.history) <= window:
            return None
        if len(self.history) == window + 1:
            prices = self.closes()
            moves = [b-a for a, b in zip(prices, prices[1:])]
            self.gain = math.fsum(max(d, 0) for d in moves) / window
            self.loss = math.fsum(max(-d, 0) for d in moves) / window
        else:
            move = self.history[-1].close - self.history[-2].close
            self.gain = (self.gain * (window-1) + max(move, 0)) / window
            self.loss = (self.loss * (window-1) + max(-move, 0)) / window
        score = 100.0 if self.gain else 50.0
        if self.loss:
            score = 100 - 100 / (1 + self.gain / self.loss)
        if score <= self.parameters["lower"]:
            return 1
        if score >= self.parameters["recovery"]:
            return 0
        return None


_REGISTRY: dict[str, type[RegisteredStrategy]] = {}


def register_strategy(strategy_type: type[RegisteredStrategy]) -> None:
    """Register a trusted Python strategy class; reject duplicate names."""
    if not issubclass(strategy_type, RegisteredStrategy):
        raise TypeError("strategy must inherit RegisteredStrategy")
    name = strategy_type.metadata.name
    if not name or name in _REGISTRY:
        raise ValueError("strategy name must be nonempty and unique")
    _REGISTRY[name] = strategy_type


def list_strategies() -> tuple[StrategyMetadata, ...]:
    return tuple(strategy.metadata for strategy in _REGISTRY.values())


def create_strategy(name: str, **parameters: int | float) -> RegisteredStrategy:
    try:
        factory: Callable[..., RegisteredStrategy] = _REGISTRY[name]
    except KeyError as error:
        raise ValueError(f"unknown strategy: {name}") from error
    return factory(**parameters)


for _strategy in (BuyAndHold, MovingAverageCrossover, TrendFollowing,
                  MeanReversion, Momentum, PriceBreakout, VolatilityBreakout,
                  EmaTrend, RsiReversion):
    register_strategy(_strategy)
