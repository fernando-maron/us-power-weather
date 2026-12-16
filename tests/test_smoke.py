"""A first test, so we know pytest and the package import work.

Real tests arrive with the real code: pagination, retries, parsing, and the
check that rerunning a day gives the same result.
"""

import us_power_weather


def test_package_imports():
    assert us_power_weather.main is not None
