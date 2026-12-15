"""Offline transport, ledger and job lifecycle checks."""

import time
import unittest
from pathlib import Path
from threading import Event
from unittest.mock import patch

from fastapi.testclient import TestClient

from backend.main import Limits, create_app
from quantengine.data import load_ohlcv_csv

API = "/api/v1"
CSV = b"""timestamp,open,high,low,close,volume
2025-01-01T00:00:00Z,9,10,9,9,100
2025-01-02T00:00:00Z,10,12,10,12,100
"""


class ResearchApiTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(create_app(Limits(max_active=1))))
        self.demo = self.client.get(API + "/data/datasets").json()[0]
        self.config = {"datasets": [self.demo["id"]], "strategy": "buy_and_hold"}

    def post(self, **kwargs):
        return self.client.post(API + "/backtests", json=self.config | kwargs)

    def upload(self, data=CSV):
        return self.client.post(
            API + "/data/upload?symbol=ABC",
            content=data,
            headers={"Content-Type": "text/csv"},
        )

    def finish(self, response):
        self.assertEqual(response.status_code, 202, response.text)
        path = API + "/backtests/" + response.json()["id"]
        for _ in range(100):
            status = self.client.get(path + "/status").json()
            if status["status"] in ("completed", "failed", "cancelled"):
                return path, status
            time.sleep(0.01)
        self.fail("Job did not finish")

    def test_hand_calculated_upload_and_replay(self):
        source = self.upload().json()
        path, run = self.finish(
            self.post(
                datasets=[source["id"]],
                benchmark="cash",
                risk={"sizing": "fixed", "fixed_units": 10},
                execution={"commission_rate": 0.001},
            )
        )
        self.assertEqual(run["status"], "completed", run)
        self.assertEqual(run["completed"], 2)
        report = self.client.get(path + "/report").json()
        result = report["result"]
        self.assertEqual(result["benchmark_equity"], [1000, 1000])
        self.assertEqual(result["fills"][0]["timestamp"], "2025-01-02T00:00:00Z")
        self.assertEqual(result["fills"][0]["price"], 10)
        self.assertAlmostEqual(result["equity"][-1]["cash"], 899.9)
        self.assertAlmostEqual(result["metrics"]["final_equity"], 1019.9)
        self.assertAlmostEqual(run["total_return"], 0.0199)
        self.assertIsNone(result["metrics"]["sharpe"])
        self.assertEqual(result["metrics"]["trades"]["total_trades"], 0)
        self.assertEqual(self.client.get(path + "/trades").json(), result["fills"])
        replay, _ = self.finish(self.post(**run["config"]))
        self.assertEqual(self.client.get(replay + "/metrics").json(), result["metrics"])

    def test_uploaded_stop_gap_report_and_replay(self):
        ids = []
        for symbol, name in [("A", "stop_gap.csv"), ("B", "open_holding.csv")]:
            source = Path(__file__).with_name("fixtures") / name
            response = self.client.post(
                API + "/data/upload",
                params={"symbol": symbol, "interval": "1d"},
                content=source.read_bytes(),
                headers={"Content-Type": "text/csv"},
            )
            self.assertEqual(response.status_code, 201, response.text)
            ids.append(response.json()["id"])
        path, run = self.finish(
            self.post(
                datasets=ids,
                initial_cash=1000,
                benchmark="cash",
                risk={"sizing": "fixed", "fixed_units": 2, "stop_loss": 0.1},
                execution={"fixed_commission": 1, "fixed_slippage": 0.5},
            )
        )
        self.assertEqual(run["status"], "completed", run)
        result = self.client.get(path + "/report").json()["result"]
        self.assertEqual([m["equity"] for m in result["equity"]], [1000, 996, 990])
        self.assertEqual(result["equity"][-1]["stale_marks"], ["B"])
        self.assertEqual(len(result["candles"]["B"]), 2)
        self.assertEqual(result["benchmark_equity"], [1000] * 3)
        self.assertEqual(
            result["decisions"],
            [
                {
                    "symbol": "A",
                    "timestamp": "2025-01-02T00:00:00Z",
                    "reason": "stop_loss",
                }
            ],
        )
        self.assertEqual(result["fills"][-1]["timestamp"], "2025-01-03T00:00:00Z")
        self.assertEqual(result["metrics"]["trades"]["asset_pnl"], {"A": -12, "B": 2})
        self.assertEqual(result["diversification"]["observations"]["A"]["B"], 1)
        self.assertIsNone(result["diversification"]["correlations"]["A"]["B"])
        replay, status = self.finish(self.post(**run["config"]))
        self.assertEqual(status["status"], "completed", status)
        self.assertNotEqual(replay, path)
        self.assertEqual(self.client.get(replay + "/report").json()["result"], result)

    def test_registry_openapi_and_portfolio(self):
        self.assertEqual(self.client.get("/openapi.json").status_code, 200)
        self.assertEqual(len(self.client.get(API + "/strategies").json()), 9)
        second = self.upload().json()["id"]
        path, run = self.finish(
            self.post(
                datasets=[self.demo["id"], second],
                strategy="moving_average_crossover",
                parameters={"short_window": 2, "long_window": 3},
                benchmark="buy_and_hold",
            )
        )
        self.assertEqual(run["status"], "completed", run)
        result = self.client.get(path + "/report").json()["result"]
        self.assertEqual(set(result["candles"]), {"ABC", "DEMO"})
        self.assertEqual(len(result["equity"]), 8)
        self.assertAlmostEqual(result["benchmark_equity"][4], 3000)
        self.assertEqual(len(self.client.get(API + "/backtests").json()), 1)

    def test_validation_and_bounds(self):
        for settings in [
            {"strategy": "invalid"},
            {"strategy": "rsi_reversion", "parameters": {"lower": 50, "recovery": 50}},
            {"risk": {"sizing": "risk"}},
            {"parameters": {"window": 5}},
            {"initial_cash": True},
            {"execution": {"delay_bars": -1}},
            {"risk": {"unknown": 1}},
            {"execution": {"commission_rate": True}},
            {"datasets": []},
            {
                "strategy": "moving_average_crossover",
                "parameters": {"short_window": 3, "long_window": 2},
            },
            {"start": "2025-01-08"},
            {"path": "private.csv"},
        ]:
            self.assertEqual(self.post(**settings).status_code, 422, settings)
        self.assertEqual(self.post(datasets=["missing"]).status_code, 404)
        self.assertEqual(self.upload(CSV.replace(b"01-02", b"01-01")).status_code, 422)
        self.assertEqual(self.upload(b"a" * 1048577).status_code, 413)
        self.assertEqual(
            self.client.get(
                API + "/health", headers={"origin": "https://other.test"}
            ).status_code,
            403,
        )

    def test_provider_and_failed_benchmark(self):
        params = {
            "symbol": "ABC",
            "provider": "yahoo",
            "start": "2025-01-01",
            "end": "2025-01-08",
            "adjusted": True,
        }
        bars = load_ohlcv_csv(Path(__file__).parents[1] / "examples/sample_prices.csv")
        with patch("backend.datasets.YahooDailyProvider.load", return_value=bars):
            response = self.client.post(API + "/data/download", json=params)
        self.assertEqual(response.status_code, 201)
        self.assertIn("dividend", response.json()["adjustment"])
        path, run = self.finish(
            self.post(datasets=[self.upload().json()["id"]], benchmark="buy_and_hold")
        )
        self.assertEqual(run["status"], "failed")
        self.assertIn("entry", run["error"])
        self.assertEqual(self.client.get(path + "/report").status_code, 409)

    def test_queue_backpressure_and_cancellation(self):
        release, entered = Event(), Event()

        def wait_for_cancel(*args, **kwargs):
            entered.set()
            release.wait(3)
            kwargs["on_progress"](1, 8)

        with patch("backend.jobs.run_portfolio_backtest", side_effect=wait_for_cancel):
            path = API + "/backtests/" + self.post().json()["id"]
            self.assertTrue(entered.wait(2))
            self.assertEqual(self.post().status_code, 429)
            self.assertEqual(
                self.client.post(path + "/cancel").json()["status"], "cancelled"
            )
            release.set()
            self.assertEqual(self.client.get(path + "/report").status_code, 409)

    def test_demo_report_matches_offline_example_and_rejects_invalid_slices(self):
        path, run = self.finish(
            self.post(
                strategy="moving_average_crossover",
                parameters={"short_window": 2, "long_window": 3},
                execution={"commission_rate": 0.001},
                risk={
                    "sizing": "risk",
                    "risk_per_trade": 0.01,
                    "stop_loss": 0.1,
                    "max_position_fraction": 0.25,
                    "max_drawdown": 0.15,
                },
                benchmark="buy_and_hold",
            )
        )
        self.assertEqual(run["status"], "completed")
        result = self.client.get(path + "/report").json()["result"]
        self.assertAlmostEqual(result["metrics"]["final_equity"], 949.9000999000999)
        self.assertEqual(result["metrics"]["trades"]["total_trades"], 1)
        self.assertEqual(len(result["fills"]), 2)
        self.assertAlmostEqual(result["sales"][0]["realized_pnl"], -50.0999000999)
        self.assertEqual(
            self.post(start="2025-01-04", end="2025-01-03").status_code, 422
        )
        clipped, _ = self.finish(self.post(start="2025-01-01", end="2025-01-03"))
        self.assertEqual(len(self.client.get(clipped + "/equity").json()), 3)

    def test_synthetic_sample_is_labeled_and_reproducible(self):
        sources = self.client.get(API + "/data/datasets").json()
        synthetic = next(d for d in sources if d["symbol"] == "SYNTH")
        self.assertEqual(synthetic["provider"], "fictional")
        self.assertEqual(synthetic["summary"]["candle_count"], 180)
        with TestClient(create_app()) as other:
            self.assertEqual(other.get(API + "/data/datasets").json(), sources)
        path, run = self.finish(self.post(datasets=[synthetic["id"]]))
        self.assertEqual(run["completed"], 180)
        self.assertEqual(len(self.client.get(path + "/drawdowns").json()), 180)
