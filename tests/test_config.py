from us_power_weather.config import AREAS


def test_area_codes_are_unique():
    codes = [area.code for area in AREAS]
    assert len(codes) == len(set(codes))


def test_coordinates_are_valid():
    for area in AREAS:
        assert -90 <= area.lat <= 90
        assert -180 <= area.lon <= 180
