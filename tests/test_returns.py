import math
import unittest

from quantengine import arithmetic_returns, compound_value, cumulative_returns, log_returns


class ArithmeticReturnsTests(unittest.TestCase):
    def test_hand_calculated_example(self) -> None:
        returns = arithmetic_returns([100, 105, 102])
        self.assertEqual(len(returns), 2)
        self.assertAlmostEqual(returns[0], 0.05)
        self.assertAlmostEqual(returns[1], -3 / 105)
        self.assertAlmostEqual((1 + returns[0]) * (1 + returns[1]) - 1, 0.02)

    def test_fewer_than_two_prices_have_no_returns(self) -> None:
        self.assertEqual(arithmetic_returns([]), [])
        self.assertEqual(arithmetic_returns([100]), [])

    def test_rejects_invalid_prices(self) -> None:
        for prices in ([100, 0], [-1, 100], [100, float("nan")], [100, float("inf")]):
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                arithmetic_returns(prices)

    def test_accepts_iterable(self) -> None:
        self.assertEqual(arithmetic_returns(iter([10, 11])), [0.1])


class CumulativeReturnsTests(unittest.TestCase):
    def test_hand_calculated_price_path(self) -> None:
        result = cumulative_returns([0.05, -3 / 105])
        self.assertAlmostEqual(result[0], 0.05)
        self.assertAlmostEqual(result[1], 0.02)
        self.assertAlmostEqual(result[-1], 102 / 100 - 1)

    def test_empty_returns(self) -> None:
        self.assertEqual(cumulative_returns([]), [])

    def test_total_loss_stays_at_total_loss(self) -> None:
        self.assertEqual(cumulative_returns([-1.0, 0.5]), [-1.0, -1.0])

    def test_rejects_nonfinite_returns(self) -> None:
        for value in (float("nan"), float("inf"), -float("inf")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                cumulative_returns([0.1, value])

    def test_compound_value_and_total_loss(self) -> None:
        self.assertAlmostEqual(compound_value(100, [0.10, 0.10]), 121)
        self.assertEqual(compound_value(100, [-1, 0.5]), 0)
        self.assertEqual(compound_value(100, []), 100)
        for start, returns in ((-1, []), (100, [-1.01]), (math.nan, [])):
            with self.subTest(start=start, returns=returns), self.assertRaises(ValueError):
                compound_value(start, returns)


class LogReturnsTests(unittest.TestCase):
    def test_hand_calculated_price_path(self) -> None:
        result = log_returns([100, 105, 102])
        self.assertEqual(len(result), 2)
        self.assertAlmostEqual(result[0], 0.04879016416943204)
        self.assertAlmostEqual(result[1], -0.028987536873252298)
        self.assertAlmostEqual(sum(result), math.log(102 / 100))
        self.assertAlmostEqual(math.expm1(sum(result)), 0.02)

    def test_fewer_than_two_prices_have_no_returns(self) -> None:
        self.assertEqual(log_returns([]), [])
        self.assertEqual(log_returns([100]), [])

    def test_rejects_nonpositive_and_nonfinite_prices(self) -> None:
        for prices in ([100, 0], [-1, 100], [100, float("nan")], [100, float("inf")]):
            with self.subTest(prices=prices), self.assertRaises(ValueError):
                log_returns(prices)


if __name__ == "__main__":
    unittest.main()
