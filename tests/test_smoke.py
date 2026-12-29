"""A first test, so we know pytest and the package import work."""

import us_power_weather


def test_package_imports():
    assert us_power_weather.__doc__
