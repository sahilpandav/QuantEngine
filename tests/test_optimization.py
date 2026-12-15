import time
import unittest
from dataclasses import replace
from fastapi.testclient import TestClient
from backend.main import create_app
from backend.datasets import synthetic_candles
from quantengine.optimization import Search, Simulation, optimize
from quantengine.risk import RiskConfig
from quantengine.data import load_ohlcv_csv
from pathlib import Path

API = "/api/v1/"


def study_result(client, route, body):
    response = client.post(API + route, json=body)
    assert response.status_code == 202, response.text
    path = API + route + "/" + response.json()["id"]
    for _ in range(300):
        status = client.get(path).json()
        if status["status"] == "completed":
            assert status["completed"] == status["total"]
            return client.get(path + "/report").json()
        assert status["status"] in ("running", "queued", "analyzing"), status
        time.sleep(0.02)
    raise AssertionError("Study timed out")


class OptimizationTests(unittest.TestCase):
    def test_hand_case_and_exclusions(self):
        bars = load_ohlcv_csv(Path("examples/sample_prices.csv"))
        model = Simulation(
            "moving_average_crossover", risk=RiskConfig(sizing="fixed", fixed_units=1)
        )
        search = Search(
            {"short_window": [2], "long_window": [3]}, objective="total_return"
        )

        def trial(settings):
            return optimize({"A": bars}, model, {}, settings).trials[0]

        # One unit bought at 20 and marked or sold at 10.
        row = trial(search)
        self.assertAlmostEqual(row.score, -0.01)
        self.assertIsNone(row.excluded)
        self.assertIn("Drawdown", trial(replace(search, max_drawdown=0.001)).excluded)
        self.assertIn("trades", trial(replace(search, min_trades=5)).excluded)
        flat = optimize({"A": bars}, model, {}, Search({})).trials[0]
        self.assertIsNone(flat.score)
        self.assertTrue(flat.excluded)

    def test_random_repeatability_and_process_order(self):
        data = {"A": synthetic_candles()[:40]}
        search = Search({"lookback": list(range(1, 16))}, method="random", max_trials=4)

        def run(settings):
            return optimize(data, Simulation("momentum"), {}, settings)

        ranked = run(search)
        self.assertEqual(len({r.parameters["lookback"] for r in ranked.trials}), 4)
        self.assertEqual(ranked, run(replace(search, workers=2)))
        self.assertNotEqual(ranked, run(replace(search, seed=3)))

    def test_bounds_and_api(self):
        with TestClient(create_app()) as client:
            key = client.get(API + "data/datasets").json()[1]["id"]
            config = {"datasets": [key], "strategy": "momentum"}
            search = {"ranges": {"lookback": [2, 3, 4]}, "objective": "total_return"}
            for patch in (
                {"workers": 5},
                {"max_trials": 2},
                {"ranges": {"name": [1]}},
                {"ranges": {"lookback": [True]}},
                {"ranges": {"lookback": [1, 1]}},
            ):
                response = client.post(
                    API + "optimization",
                    json={"config": config, "search": search | patch},
                )
                self.assertEqual(response.status_code, 422, response.text)
            report = study_result(
                client, "optimization", dict(config=config, search=search)
            )
            rows = report["result"]["trials"]
            self.assertEqual(len(rows), 3)
            self.assertGreaterEqual(rows[0]["score"], rows[1]["score"])
            self.assertEqual(client.get(API + "backtests").json(), [])
