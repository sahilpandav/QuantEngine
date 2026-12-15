"""API contracts. The engine remains the authority on execution and risk rules."""

from dataclasses import fields
from datetime import date, datetime
from typing import Annotated, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictFloat,
    StrictInt,
    model_validator,
)

from quantengine.analytics import PerformanceReport
from quantengine.data import Candle
from quantengine.dataset import DatasetSummary
from quantengine.optimization import Search, Objective, Rankings
from quantengine.orders import ExecutionConfig, ExecutionFill, Order
from quantengine.portfolio_analysis import Diversification
from quantengine.portfolio import PortfolioSnapshot, ClosedPosition
from quantengine.risk import RiskConfig, RiskDecision
from quantengine.validation import Plan, Validation
from quantengine.strategies import create_strategy

Symbol = Annotated[str, Field(pattern=r"^[A-Z0-9][A-Z0-9.\-]{0,23}$")]
Interval = Literal["1d", "1h", "15m", "5m", "1m"]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class Download(Input):
    provider: Literal["yahoo", "binance"]
    symbol: Symbol
    interval: Interval = "1d"
    start: date
    end: date
    adjusted: bool = Field(default=False, strict=True)


class Dataset(BaseModel):
    id: str
    symbol: str
    provider: str
    interval: Interval
    adjustment: str
    summary: DatasetSummary
    gaps: int | None
    request: Download | None = None


class Config(Input):
    datasets: list[Annotated[str, Field(max_length=64)]] = Field(
        min_length=1, max_length=8
    )
    start: date | None = None
    end: date | None = None
    strategy: str = Field(pattern=r"^[a-z_]{1,64}$")
    parameters: dict[str, StrictInt | StrictFloat] = Field(
        default_factory=dict, max_length=16
    )
    initial_cash: StrictFloat = Field(default=1000, gt=0, le=1e12)
    currency: str = Field(default="USD", pattern="^[A-Z]{3}$")
    allocation_fraction: StrictFloat | None = Field(default=None, gt=0, le=1)
    risk: RiskConfig = RiskConfig()
    execution: ExecutionConfig = ExecutionConfig()
    periods_per_year: StrictFloat = Field(default=365, ge=1, le=1_000_000)
    annual_risk_free_rate: StrictFloat = Field(default=0, gt=-1, le=10)
    confidence: StrictFloat = Field(default=0.95, gt=0, lt=1)
    benchmark: Literal["cash", "risk_free", "buy_and_hold"] | None = None

    @model_validator(mode="before")
    @classmethod
    def reject_unknown_settings(cls, values):
        # Vanilla dataclasses otherwise discard unrecognized keys during parsing.
        if isinstance(values, dict):
            for name, kind in (("execution", ExecutionConfig), ("risk", RiskConfig)):
                settings = values.get(name, {})
                if not isinstance(settings, dict):
                    continue
                if set(settings) - {f.name for f in fields(kind)}:
                    raise ValueError(f"Unknown {name} option")
                for key, value in settings.items():
                    if key == "sizing" or value is None:
                        continue
                    if type(value) not in (int, float):
                        raise ValueError(f"Expected a number for {key}")
        return values

    @model_validator(mode="after")
    def validate_settings(self) -> Self:
        if self.start and self.end and self.start > self.end:
            raise ValueError("Start must not follow end")
        if len(set(self.datasets)) != len(self.datasets):
            raise ValueError("Select each dataset only once")
        if "name" in self.parameters or any(
            abs(v) > 1e9 for v in self.parameters.values()
        ):
            raise ValueError("Invalid strategy parameters")
        self.parameters = create_strategy(self.strategy, **self.parameters).parameters
        return self


class SearchInput(Input):
    ranges: dict[
        str, Annotated[list[StrictInt | StrictFloat], Field(max_length=128)]
    ] = Field(max_length=16)
    method: Literal["grid", "random"] = "grid"
    objective: Objective = "sharpe"
    max_trials: StrictInt = 32
    workers: StrictInt = 1
    seed: StrictInt = 42
    min_trades: StrictInt = 0
    max_drawdown: StrictFloat = 1

    def engine(self) -> Search:
        return Search(**self.model_dump())


class Study(Input):
    config: Config
    search: SearchInput

    @model_validator(mode="after")
    def check_search(self) -> Self:
        self.search.engine().candidates(self.config.strategy, self.config.parameters)
        return self


class PlanInput(Input):
    mode: Literal["holdout", "rolling", "expanding"] = "rolling"
    train_bars: StrictInt = 90
    test_bars: StrictInt = 45
    samples: StrictInt = 500
    block: StrictInt = 5
    fee_bps: StrictFloat = 10
    slip_bps: StrictFloat = 10

    def engine(self) -> Plan:
        return Plan(**self.model_dump())


class ValidationRequest(Study):
    plan: PlanInput


class Run(BaseModel):
    plan: PlanInput | None = None
    search: SearchInput | None = None
    id: str
    created: datetime
    config: Config
    datasets: list[Dataset]
    engine_version: str
    strategy_version: str
    status: Literal[
        "queued", "running", "analyzing", "completed", "cancelled", "failed"
    ] = "queued"
    completed: int = 0
    total: int = 0
    error: str | None = None
    total_return: float | None = None


class Result(BaseModel):
    diversification: Diversification
    strategy_description: str
    metrics: PerformanceReport
    equity: list[PortfolioSnapshot]
    candles: dict[str, list[Candle]]
    fills: list[ExecutionFill]
    sales: list[ClosedPosition]
    orders: list[Order]
    decisions: list[RiskDecision]
    benchmark_equity: list[float] | None


class StudyReport(BaseModel):
    run: Run
    result: Rankings | Validation


class Report(BaseModel):
    run: Run
    result: Result
