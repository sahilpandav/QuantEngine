"""Performance reports for dated, regularly sampled portfolio snapshots."""

import json
import math
from dataclasses import asdict, dataclass
from datetime import timezone
from statistics import fmean, stdev
from typing import Literal

from quantengine.annualization import annualized_arithmetic_return, annualized_volatility
from quantengine.benchmarks import Benchmark
from quantengine.acceleration import drawdown_array
from quantengine.portfolio_backtest import PortfolioBacktestResult
from quantengine.regression import linear_regression
from quantengine.returns import cumulative_returns
from quantengine.trade_metrics import TradeMetrics, trade_metrics


@dataclass(frozen=True)
class PerformanceReport:
    start: str
    end: str
    periods_per_year: float
    annual_risk_free_rate: float
    confidence: float
    benchmark_name: str | None
    returns: dict[str, float]
    cumulative_returns: dict[str, float]
    daily_returns: dict[str, float]
    monthly_returns: dict[str, float]
    yearly_returns: dict[str, float]
    total_return: float
    annualized_return: float | None
    cagr: float | None
    drawdowns: dict[str, float]
    max_drawdown: float
    average_drawdown: float
    longest_drawdown_periods: int
    recovery_periods: int | None
    annualized_volatility: float | None
    downside_deviation: float | None
    historical_var: float | None
    expected_shortfall: float | None
    sharpe: float | None
    sortino: float | None
    calmar: float | None
    benchmark_returns: dict[str, float] | None
    benchmark_total_return: float | None
    excess_returns: dict[str, float] | None
    tracking_error: float | None
    information_ratio: float | None
    alpha: float | None
    beta: float | None
    final_equity: float
    net_profit: float
    current_exposure: float | None
    average_exposure: float | None
    cash_utilization: float | None
    stale_observations: int
    trades: TradeMetrics

    def to_json(self) -> str:
        """Preserve undefined values as JSON null and reject nonfinite numbers."""
        return json.dumps(asdict(self), allow_nan=False, indent=2)


def benchmark_curve(initial_cash: float, report: PerformanceReport) -> list[float] | None:
    """Rebase aligned benchmark returns onto the portfolio's first mark."""
    if report.benchmark_returns is None:
        return None
    changes = cumulative_returns(report.benchmark_returns.values())
    return [initial_cash, *(initial_cash * (1 + change) for change in changes)]


def _calendar_returns(keys: list[str], equity: list[float], width: int) -> dict[str, float]:
    """Compound each observed UTC bucket from the preceding bucket's last mark."""
    result = {}
    prior = equity[0]
    last_key = None
    for index in range(1, len(keys)):
        # Reuse the already-normalized UTC ISO keys for year, month and day.
        key = keys[index][:width]
        if key != last_key:
            prior = equity[index - 1]
            last_key = key
        result[key] = equity[index] / prior - 1
    return result


def _durations(drawdowns: list[float]) -> tuple[int, int | None]:
    """Longest underwater run and time from first deepest trough to recovery."""
    longest = current = 0
    for value in drawdowns:
        current = current + 1 if value < 0 else 0
        longest = max(longest, current)
    if not longest:
        return 0, None
    trough = drawdowns.index(min(drawdowns))
    recovery = next((i - trough for i in range(trough + 1, len(drawdowns))
                     if drawdowns[i] == 0), None)
    return longest, recovery


def _tail(returns: list[float], confidence: float) -> tuple[float | None, float | None]:
    """Historical loss quantile and mean of the worst tail with fractional boundary mass."""
    if not returns:
        return None, None
    losses = sorted((-r for r in returns), reverse=True)
    mass = (1 - confidence) * len(losses)
    if round(mass) > 0 and math.isclose(mass, round(mass), abs_tol=1e-12, rel_tol=0):
        mass = round(mass)
    whole = int(mass)
    boundary = losses[min(whole, len(losses) - 1)]
    expected = (math.fsum(losses[:whole]) + (mass - whole) * boundary) / mass
    return boundary, expected


def _ratio(numerator: float | None, denominator: float | None) -> float | None:
    if numerator is None or not denominator:
        return None
    return numerator / denominator


def _constant(values: list[float]) -> bool:
    """Ignore roundoff from dividing consecutive floating-point equity marks."""
    return max(values) - min(values) <= 1e-15


def analyze_portfolio(
    run: PortfolioBacktestResult, *, periods_per_year: float,
    annual_risk_free_rate: float = 0.0, confidence: float = 0.95,
    benchmark: Benchmark | Literal["cash", "risk_free"] | None = None,
) -> PerformanceReport:
    """Use the first (cash-only) snapshot as baseline and one return per later mark.

    Caller supplies a calendar-consistent observation frequency. CAGR uses actual
    elapsed UTC time on a 365.25-day basis. Cash earns zero in the simulated ledger.
    """
    for value in (periods_per_year, annual_risk_free_rate, confidence):
        if isinstance(value, bool) or not math.isfinite(value):
            raise ValueError("report settings must be finite numbers")
    if periods_per_year <= 0 or annual_risk_free_rate <= -1 or not 0 < confidence < 1:
        raise ValueError("invalid frequency, annual risk-free rate or confidence")
    rows = run.snapshots
    if not rows:
        raise ValueError("at least one portfolio snapshot is required")
    stamps = [row.timestamp.astimezone(timezone.utc) for row in rows]
    keys = [stamp.isoformat() for stamp in stamps]
    equity = [row.equity for row in rows]
    if any(b <= a for a, b in zip(stamps, stamps[1:])):
        raise ValueError("snapshot timestamps must increase")
    if equity[0] != run.portfolio.initial_cash or any(x <= 0 for x in equity[:-1]):
        raise ValueError("expected initial cash baseline and positive interval starting equity")
    dd = drawdown_array(equity).tolist()
    longest, recovery = _durations(dd)
    maximum = abs(min(dd))
    r = [b / a - 1 for a, b in zip(equity, equity[1:])]
    total = equity[-1] / equity[0] - 1
    k = periods_per_year
    rf = math.expm1(math.log1p(annual_risk_free_rate) / k)
    excess = [x - rf for x in r]
    annual = annualized_arithmetic_return(r, k) if r else None
    premium = fmean(excess) * k if r else None
    vol = None
    if len(r) >= 2:
        vol = 0.0 if _constant(r) else annualized_volatility(r, k)
    downside = math.sqrt(fmean(min(0, x) ** 2 for x in excess) * k) if r else None
    var, es = _tail(r, confidence)
    years = (stamps[-1] - stamps[0]).total_seconds() / (365.25 * 86400)
    cagr = None
    if years:
        try:
            cagr = math.expm1(math.log1p(total) / years) if total > -1 else -1.0
        except OverflowError:
            cagr = None  # Growth cannot be represented at this horizon.

    name = benchmark_total = tracking = information = alpha = beta = None
    benchmark_series = active_series = None
    if benchmark is not None:
        if isinstance(benchmark, Benchmark):
            name, b = benchmark.name, benchmark.aligned(stamps)
        elif benchmark in ("cash", "risk_free"):
            name = benchmark
            b = [0.0 if name == "cash" else rf] * len(r)
        else:
            raise ValueError("unknown benchmark")
        active = [x - y for x, y in zip(r, b)]
        benchmark_series = dict(zip(keys[1:], b))
        active_series = dict(zip(keys[1:], active))
        benchmark_total = math.prod(1 + x for x in b) - 1
        if len(r) >= 2:
            tracking = 0.0 if _constant(active) else stdev(active) * math.sqrt(k)
            information = _ratio(fmean(active) * k, tracking)
            if not _constant(b):
                model = linear_regression([x - rf for x in b], excess)
                beta, alpha = model.slope, model.intercept * k

    trades = trade_metrics(run)
    net = equity[-1] - equity[0]
    if not math.isclose(math.fsum(trades.asset_pnl.values()), net, abs_tol=1e-8):
        raise ValueError("fill contributions do not reconcile with portfolio profit")
    return PerformanceReport(
        start=keys[0], end=keys[-1], periods_per_year=k,
        annual_risk_free_rate=annual_risk_free_rate, confidence=confidence,
        benchmark_name=name, returns=dict(zip(keys[1:], r)),
        cumulative_returns={key: value / equity[0] - 1 for key, value in zip(keys, equity)},
        daily_returns=_calendar_returns(keys, equity, 10),
        monthly_returns=_calendar_returns(keys, equity, 7),
        yearly_returns=_calendar_returns(keys, equity, 4),
        total_return=total, annualized_return=annual, cagr=cagr,
        drawdowns=dict(zip(keys, dd)), max_drawdown=maximum,
        average_drawdown=-fmean(dd), longest_drawdown_periods=longest,
        recovery_periods=recovery, annualized_volatility=vol,
        downside_deviation=downside, historical_var=var, expected_shortfall=es,
        sharpe=_ratio(premium, vol), sortino=_ratio(premium, downside),
        calmar=_ratio(cagr, maximum), benchmark_returns=benchmark_series,
        benchmark_total_return=benchmark_total, excess_returns=active_series,
        tracking_error=tracking, information_ratio=information, alpha=alpha, beta=beta,
        final_equity=equity[-1], net_profit=net,
        current_exposure=rows[-1].exposure if equity[-1] else None,
        average_exposure=fmean(row.exposure for row in rows) if equity[-1] else None,
        cash_utilization=1 - rows[-1].cash / equity[-1] if equity[-1] else None,
        stale_observations=sum(bool(row.stale_marks) for row in rows), trades=trades,
    )
