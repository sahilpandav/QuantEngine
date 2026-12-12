"""Check an installed QuantEngine package from outside the repository root."""

import math
from importlib.metadata import version

from quantengine import arithmetic_returns


def main() -> None:
    package_version = version("quantengine")
    result = arithmetic_returns([100.0, 105.0])
    if len(result) != 1 or not math.isclose(result[0], 0.05, abs_tol=1e-12):
        raise AssertionError(f"unexpected arithmetic return: {result}")
    print(f"QuantEngine {package_version}: installed import and return calculation OK")


if __name__ == "__main__":
    main()
