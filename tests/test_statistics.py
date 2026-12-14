import math
import statistics
import unittest

from quantengine import correlation, covariance, mean, median, standard_deviation, variance


class StatisticsTests(unittest.TestCase):
    def test_hand_calculated_returns(self) -> None:
        returns = [0.01, 0.02, 0.03]
        self.assertAlmostEqual(mean(returns), 0.02)
        self.assertAlmostEqual(variance(returns), 0.0001)
        self.assertAlmostEqual(variance(returns, ddof=0), 0.0002 / 3)
        self.assertAlmostEqual(standard_deviation(returns), 0.01)

    def test_matches_standard_library_reference(self) -> None:
        values = [0.04, -0.02, 0.01, 0.03, -0.01]
        self.assertAlmostEqual(mean(values), statistics.mean(values))
        self.assertAlmostEqual(variance(values), statistics.variance(values))
        self.assertAlmostEqual(variance(values, ddof=0), statistics.pvariance(values))
        self.assertAlmostEqual(standard_deviation(values), statistics.stdev(values))

    def test_single_observation(self) -> None:
        self.assertEqual(mean([0.02]), 0.02)
        self.assertEqual(variance([0.02], ddof=0), 0.0)
        with self.assertRaises(ValueError):
            variance([0.02])

    def test_rejects_empty_nonfinite_and_invalid_ddof(self) -> None:
        for calculation in (mean, variance, standard_deviation):
            with self.subTest(calculation=calculation), self.assertRaises(ValueError):
                calculation([])
            with self.subTest(calculation=calculation), self.assertRaises(ValueError):
                calculation([0.01, math.nan])
        with self.assertRaises(ValueError):
            variance([0.01, 0.02], ddof=2)

    def test_median_covariance_and_correlation(self) -> None:
        self.assertEqual(median([3, 1, 2]), 2)
        self.assertEqual(median([4, 1, 3, 2]), 2.5)
        a, b = [0.01, 0.02, 0.03], [0.02, 0.04, 0.06]
        self.assertAlmostEqual(covariance(a, b), 0.0002)
        self.assertAlmostEqual(covariance(a, b, ddof=0), 0.0004 / 3)
        self.assertAlmostEqual(correlation(a, b), 1)
        self.assertAlmostEqual(correlation(a, list(reversed(b))), -1)
        self.assertAlmostEqual(covariance(a, b), statistics.covariance(a, b))
        self.assertAlmostEqual(correlation(a, b), statistics.correlation(a, b))

    def test_paired_statistics_reject_undefined_cases(self) -> None:
        for operation in (covariance, correlation):
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                operation([1, 2], [1])
            with self.subTest(operation=operation), self.assertRaises(ValueError):
                operation([1, math.nan], [1, 2])
        with self.assertRaises(ValueError):
            covariance([1], [2])
        with self.assertRaises(ValueError):
            covariance([1, 2], [2, 3], ddof=2)
        with self.assertRaises(ValueError):
            correlation([1, 1], [2, 3])
        with self.assertRaises(ValueError):
            median([])


if __name__ == "__main__":
    unittest.main()
