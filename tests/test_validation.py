import unittest
from dataclasses import replace
from pathlib import Path
from fastapi.testclient import TestClient
from backend.datasets import synthetic_candles
from backend.main import create_app
from quantengine.data import load_ohlcv_csv
from quantengine.optimization import Search, Simulation
from quantengine.risk import RiskConfig
from quantengine.validation import Plan, bootstrap, validate
from tests.test_optimization import API, study_result


class ValidationTests(unittest.TestCase):
    def test_windows_and_bounds(self):
        p = Plan(train_bars=6, test_bars=3, block=1)
        self.assertEqual(p.windows(13, 1), [(0, 6, 9), (3, 9, 12)])
        self.assertEqual(
            replace(p, mode="expanding").windows(13, 1), [(0, 6, 9), (0, 9, 12)]
        )
        self.assertEqual(replace(p, mode="holdout").windows(13, 1), [(0, 6, 13)])
        for size, trials in [(8, 1), (13, 65), (100, 1)]:
            with self.assertRaises(ValueError):
                p.windows(size, trials)

    def test_hand_holdout_stress(self):
        bars = load_ohlcv_csv(Path("examples/sample_prices.csv"))
        result = validate(
            {"A": bars},
            Simulation("buy_and_hold", risk=RiskConfig(sizing="fixed", fixed_units=1)),
            {},
            Search({}, objective="total_return"),
            Plan(mode="holdout", train_bars=4, block=1),
        )
        self.assertAlmostEqual(result.folds[0].train.total_return, 0.01)
        self.assertAlmostEqual(result.linked_return, -0.02)
        self.assertAlmostEqual(result.stress_returns["commission"], -0.02003)
        self.assertAlmostEqual(result.stress_returns["slippage"], -0.02003)
        self.assertAlmostEqual(list(result.equity.values())[-1], 980)
        self.assertIsNone(result.regime_means["up"])

    def test_later_prices_cannot_change_first_choice(self):
        bars = synthetic_candles()

        def run(data):
            return validate(
                {"A": data},
                Simulation("momentum"),
                {},
                Search({"lookback": [1, 3, 8]}),
                Plan(),
            )

        original = run(bars)
        changed = run(
            bars[:90]
            + [
                replace(
                    b,
                    open=b.open * 2,
                    high=b.high * 2,
                    low=b.low * 2,
                    close=b.close * 2,
                )
                for b in bars[90:]
            ]
        )
        self.assertEqual(original.folds[0].train, changed.folds[0].train)
        a, b = original.folds
        self.assertLess(a.end, b.split)
        self.assertAlmostEqual(
            original.linked_return,
            (1 + a.test.total_return) * (1 + b.test.total_return) - 1,
        )
        with self.assertRaisesRegex(ValueError, "identical"):
            validate(
                {"A": bars, "B": bars[1:]},
                Simulation("momentum"),
                {},
                Search({}),
                Plan(),
            )

    def test_block_distribution(self):
        dist = bootstrap([0.1, -0.1], 100, 2, 42)
        self.assertAlmostEqual(dist.p05, -0.01)
        self.assertAlmostEqual(dist.p95, -0.01)
        self.assertEqual(dist.loss_frequency, 1)
        self.assertEqual(sum(dist.counts), 100)
        self.assertEqual(
            bootstrap([0.1, -0.2, 0.3], 100, 1, 42),
            bootstrap([0.1, -0.2, 0.3], 100, 1, 42),
        )

    def test_validation_api(self):
        with TestClient(create_app()) as client:
            key = client.get(API + "data/datasets").json()[1]["id"]
            body = {
                "config": {"datasets": [key], "strategy": "moving_average_crossover"},
                "search": {
                    "ranges": {"short_window": [3, 5, 8], "long_window": [15, 20, 30]}
                },
                "plan": {},
            }
            report = study_result(client, "validation", body)
            self.assertEqual(len(report["result"]["folds"]), 2)
            self.assertEqual(
                client.get(API + "optimization/" + report["run"]["id"]).status_code, 404
            )
            for plan in (
                {"train_bars": 999},
                {"test_bars": 1},
                {"samples": 2001},
                {"block": True},
            ):
                self.assertEqual(
                    client.post(
                        API + "validation", json=body | {"plan": plan}
                    ).status_code,
                    422,
                )
