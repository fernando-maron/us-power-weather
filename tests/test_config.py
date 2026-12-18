from us_power_weather import config
from us_power_weather.config import AREAS


def test_area_codes_are_unique():
    codes = [area.code for area in AREAS]
    assert len(codes) == len(set(codes))


def test_coordinates_are_valid():
    for area in AREAS:
        assert -90 <= area.lat <= 90
        assert -180 <= area.lon <= 180


def test_daily_load_looks_back_further_than_the_provisional_window():
    # If it did not, an hour would never be fetched again after turning 3 days
    # old, so it would stay provisional forever.
    assert config.DAILY_REFETCH_DAYS > config.PROVISIONAL_DAYS
