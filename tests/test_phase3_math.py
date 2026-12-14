import math
import statistics
import unittest

from quantengine import (annualized_arithmetic_return, annualized_geometric_return,
                         annualized_volatility, expected_value,
                         exponentially_weighted_mean, exponentially_weighted_variance,
                         linear_regression, normal_cdf, normal_pdf, rolling_mean,
                         rolling_standard_deviation, rolling_z_scores, z_scores)


class TimeSeriesTests(unittest.TestCase):
    def test_rolling_hand_calculation_and_warmup(self) -> None:
        self.assertEqual(rolling_mean([1, 2, 3], 2), [None, 1.5, 2.5])
        self.assertEqual(rolling_standard_deviation([1, 2, 3], 2),
                         [None, math.sqrt(0.5), math.sqrt(0.5)])
        self.assertEqual(rolling_mean([], 2), [])
        self.assertEqual(rolling_mean([1], 2), [None])
        self.assertEqual(rolling_z_scores([1, 2, 3], 3)[:2], [None, None])
        self.assertAlmostEqual(rolling_z_scores([1, 2, 3], 3)[2],
                               1 / math.sqrt(2 / 3))
        self.assertEqual(rolling_z_scores([2, 2, 2], 2), [None, None, None])

    def test_z_scores_reference_and_undefined_cases(self) -> None:
        values = [1, 2, 3]
        scores = z_scores(values)
        self.assertAlmostEqual(scores[0], (1 - statistics.mean(values)) /
                               statistics.pstdev(values))
        self.assertAlmostEqual(sum(scores), 0)
        for operation in (lambda: z_scores([1, 1]),
                          lambda: rolling_mean([1], 0),
                          lambda: rolling_standard_deviation([1], 1),
                          lambda: rolling_z_scores([1, math.inf], 2)):
            with self.assertRaises(ValueError):
                operation()

    def test_exponentially_weighted_hand_calculation(self) -> None:
        self.assertEqual(exponentially_weighted_mean([1, 3, 5], 0.5), [1, 2, 3.5])
        self.assertEqual(exponentially_weighted_variance([1, 3, 5], 0.5),
                         [0, 1, 2.75])
        self.assertEqual(exponentially_weighted_mean([], 0.5), [])
        self.assertEqual(exponentially_weighted_variance([], 0.5), [])
        for alpha in (0, -0.1, 1.1, math.nan):
            with self.subTest(alpha=alpha), self.assertRaises(ValueError):
                exponentially_weighted_mean([1, 2], alpha)


class AnnualizationTests(unittest.TestCase):
    def test_arithmetic_geometric_and_volatility(self) -> None:
        self.assertAlmostEqual(annualized_arithmetic_return([0.1, 0.1], 2), 0.2)
        self.assertAlmostEqual(annualized_geometric_return([0.1, 0.1], 2), 0.21)
        self.assertAlmostEqual(annualized_geometric_return([0.1, -0.1], 2), -0.01)
        self.assertAlmostEqual(annualized_volatility([0.01, 0.02, 0.03], 4), 0.02)
        self.assertAlmostEqual(annualized_volatility([0.01, 0.02, 0.03], 4),
                               statistics.stdev([0.01, 0.02, 0.03]) * 2)
        self.assertEqual(annualized_geometric_return([-1, 0.5], 12), -1)

    def test_annualization_requires_frequency_and_enough_data(self) -> None:
        for frequency in (0, -1, math.inf):
            with self.subTest(frequency=frequency), self.assertRaises(ValueError):
                annualized_arithmetic_return([0.01], frequency)
        with self.assertRaises(ValueError):
            annualized_geometric_return([], 252)
        with self.assertRaises(ValueError):
            annualized_geometric_return([-1.1], 252)
        with self.assertRaises(ValueError):
            annualized_volatility([0.01], 252)


class ProbabilityAndRegressionTests(unittest.TestCase):
    def test_discrete_expectation_and_normal_reference(self) -> None:
        self.assertAlmostEqual(expected_value([-1, 2], [0.25, 0.75]), 1.25)
        normal = statistics.NormalDist(mu=1, sigma=2)
        self.assertAlmostEqual(normal_pdf(2, 1, 2), normal.pdf(2))
        self.assertAlmostEqual(normal_cdf(2, 1, 2), normal.cdf(2))
        self.assertAlmostEqual(normal_cdf(0), 0.5)
        for outcomes, weights in (([1, 2], [1]), ([1, 2], [0.2, 0.2]),
                                  ([1, 2], [-0.1, 1.1])):
            with self.subTest(outcomes=outcomes, weights=weights), self.assertRaises(ValueError):
                expected_value(outcomes, weights)
        with self.assertRaises(ValueError):
            normal_pdf(0, sigma=0)

    def test_regression_hand_calculation_and_reference(self) -> None:
        result = linear_regression([1, 2, 3], [2, 4, 6])
        self.assertAlmostEqual(result.slope, 2)
        self.assertAlmostEqual(result.intercept, 0)
        self.assertAlmostEqual(result.r_squared, 1)
        reference = statistics.linear_regression([1, 2, 3], [2, 4, 6])
        self.assertAlmostEqual(result.slope, reference.slope)
        self.assertAlmostEqual(result.intercept, reference.intercept)
        imperfect = linear_regression([1, 2, 3], [1, 3, 2])
        self.assertAlmostEqual(imperfect.slope, 0.5)
        self.assertAlmostEqual(imperfect.r_squared, 0.25)
        self.assertIsNone(linear_regression([1, 2, 3], [4, 4, 4]).r_squared)
        with self.assertRaises(ValueError):
            linear_regression([1, 1], [2, 3])
        with self.assertRaises(ValueError):
            linear_regression([1], [2])


if __name__ == "__main__":
    unittest.main()
