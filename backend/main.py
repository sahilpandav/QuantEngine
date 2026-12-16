"""Run from the checkout with uvicorn backend.main:app --host 127.0.0.1."""

from importlib.metadata import version
import logging
import os
from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import APIRouter, Body, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from quantengine.analytics import PerformanceReport
from quantengine.data import Candle
from quantengine.orders import ExecutionFill
from quantengine.portfolio import PortfolioSnapshot
from quantengine.strategies import StrategyMetadata, list_strategies

from .datasets import MINUTES, Catalog
from .jobs import Jobs
from .schemas import (
    Config,
    Dataset,
    Download,
    Interval,
    Report,
    Run,
    Symbol,
    Study,
    StudyReport,
    ValidationRequest,
)

log = logging.getLogger("uvicorn.error")
ORIGINS = ["http://127.0.0.1:5173", "http://localhost:5173"]


@dataclass(frozen=True)
class Limits:
    max_bars: int = 5000
    max_bytes: int = 1048576
    max_datasets: int = 20
    max_runs: int = 20
    max_active: int = 4
    timeout_seconds: int = 30

    @classmethod
    def environment(cls):
        values = {
            k: int(os.getenv("QE_" + k.upper(), v)) for k, v in vars(cls()).items()
        }
        if min(values.values()) < 1 or values["max_bars"] < 8:
            raise ValueError("Use positive limits with room for the eight-bar sample")
        return cls(**values)


class BodyLimit:
    """Cap actual streamed bytes before FastAPI parses JSON or CSV."""

    def __init__(self, app: ASGIApp, limit: int):
        self.app, self.limit = app, limit

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http" and scope["method"] == "POST":
            request = Request(scope, receive)
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > self.limit:
                    response = JSONResponse(
                        {"detail": "Request too large"}, status_code=413
                    )
                    return await response(scope, receive, send)
                body.extend(chunk)

            async def replay():
                return {"type": "http.request", "body": bytes(body)}

            return await self.app(scope, replay, send)
        return await self.app(scope, receive, send)


def create_app(limits: Limits | None = None) -> FastAPI:
    limits = limits or Limits.environment()
    catalog = Catalog(limits.max_bars, limits.max_datasets)
    jobs = Jobs(limits.max_runs, limits.max_active, limits.timeout_seconds)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        jobs.close()

    api = FastAPI(version=version("quantengine"), title="QuantEngine • Local research", lifespan=lifespan)
    api.add_middleware(BodyLimit, limit=limits.max_bytes)
    api.add_middleware(
        CORSMiddleware,
        allow_origins=ORIGINS,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
    )
    routes = APIRouter(prefix="/api/v1")

    @api.middleware("http")
    async def log_requests(request: Request, call_next):
        origin = request.headers.get("origin")
        if (
            origin
            and origin not in ORIGINS
            and origin != str(request.base_url).rstrip("/")
        ):
            return JSONResponse({"detail": "Unknown origin"}, status_code=403)
        response = await call_next(request)
        log.info(
            "api method=%s route=%s status=%s",
            request.method,
            getattr(request.scope.get("route"), "path", "unknown"),
            response.status_code,
        )
        return response

    @api.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError):
        first = exc.errors()[0]
        field = ".".join(str(part) for part in first["loc"])
        return JSONResponse({"detail": f"{field}: {first['msg']}"}, status_code=422)

    @api.exception_handler(ValueError)
    async def invalid(request: Request, exc: ValueError):
        return JSONResponse({"detail": str(exc)}, status_code=422)

    @routes.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @routes.get("/data/providers")
    def providers() -> dict[str, list[str]]:
        return {"csv": list(MINUTES), "binance": list(MINUTES), "yahoo": ["1d"]}

    @routes.get("/data/datasets")
    def datasets() -> list[Dataset]:
        return catalog.datasets()

    @routes.get("/data/datasets/{key}")
    def preview(key: str) -> list[Candle]:
        return catalog.get(key)[1]

    @routes.post("/data/upload", status_code=201)
    def upload(
        symbol: Symbol,
        body: bytes = Body(media_type="text/csv"),
        interval: Interval = "1d",
    ) -> Dataset:
        return catalog.upload(symbol, interval, body)

    @routes.post("/data/download", status_code=201)
    def download(spec: Download) -> Dataset:
        return catalog.download(spec)

    @routes.get("/strategies")
    def strategies() -> tuple[StrategyMetadata, ...]:
        return list_strategies()

    @routes.get("/strategies/{name}")
    def strategy(name: str) -> StrategyMetadata:
        for item in list_strategies():
            if item.name == name:
                return item
        raise HTTPException(404, "Unknown strategy")

    @routes.post("/validation", status_code=202)
    def validate(study: ValidationRequest) -> Run:
        sources, data = catalog.select(study.config)
        trials = study.search.engine().candidates(
            study.config.strategy, study.config.parameters
        )
        study.plan.engine().windows(len(next(iter(data.values()))), len(trials))
        return jobs.submit(
            study.config, sources, data, search=study.search, plan=study.plan
        )

    @routes.get("/validation/{key}")
    def validation_status(key: str) -> Run:
        return jobs.status(key, study=True, validation=True)

    @routes.post("/validation/{key}/cancel")
    def cancel_validation(key: str) -> Run:
        return jobs.status(key, study=True, validation=True, cancel=True)

    @routes.get("/validation/{key}/report")
    def validation_report(key: str) -> StudyReport:
        return jobs.study_report(key, validation=True)

    @routes.post("/optimization", status_code=202)
    def optimize(study: Study) -> Run:
        return jobs.submit(
            study.config, *catalog.select(study.config), search=study.search
        )

    @routes.get("/optimization/{key}")
    def study_status(key: str) -> Run:
        return jobs.status(key, study=True)

    @routes.post("/optimization/{key}/cancel")
    def cancel_study(key: str) -> Run:
        return jobs.status(key, study=True, cancel=True)

    @routes.get("/optimization/{key}/report")
    def study_report(key: str) -> StudyReport:
        return jobs.study_report(key)

    @routes.post("/backtests", status_code=202)
    def start(config: Config) -> Run:
        return jobs.submit(config, *catalog.select(config))

    @routes.get("/backtests")
    def history() -> list[Run]:
        return jobs.history()

    @routes.get("/backtests/{key}")
    @routes.get("/backtests/{key}/status")
    def status(key: str) -> Run:
        return jobs.status(key)

    @routes.post("/backtests/{key}/cancel")
    def cancel(key: str) -> Run:
        return jobs.status(key, cancel=True)

    @routes.get("/backtests/{key}/report")
    def report(key: str) -> Report:
        return jobs.report(key)

    @routes.get("/backtests/{key}/metrics")
    def metrics(key: str) -> PerformanceReport:
        return jobs.report(key).result.metrics

    @routes.get("/backtests/{key}/equity")
    def equity(key: str) -> list[PortfolioSnapshot]:
        return jobs.report(key).result.equity

    @routes.get("/backtests/{key}/trades")
    def trades(key: str) -> list[ExecutionFill]:
        return jobs.report(key).result.fills

    @routes.get("/backtests/{key}/drawdowns")
    def drawdowns(key: str) -> dict[str, float]:
        return jobs.report(key).result.metrics.drawdowns

    api.include_router(routes)
    return api


app = create_app()
