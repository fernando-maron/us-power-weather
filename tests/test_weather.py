"""Tests for weather.py. Read the test names first: they say what it promises."""

from us_power_weather import config, weather

CISO = config.AREAS[0]  # Los Angeles


def test_asks_for_the_coordinates_of_the_area():
    params = weather.build_params(CISO, "2026-12-10", "2026-12-12")

    assert params["latitude"] == CISO.lat
    assert params["longitude"] == CISO.lon


def test_asks_for_the_dates_hourly_temperature_in_utc():
    params = weather.build_params(CISO, "2026-12-10", "2026-12-12")

    assert params["start_date"] == "2026-12-10"
    assert params["end_date"] == "2026-12-12"
    assert params["hourly"] == "temperature_2m"
    assert params["timezone"] == "UTC"


def test_several_variables_are_sent_as_one_comma_separated_text(monkeypatch):
    monkeypatch.setattr(
        config, "WEATHER_VARIABLES", ["temperature_2m", "relative_humidity_2m"]
    )

    params = weather.build_params(CISO, "2026-12-10", "2026-12-12")

    assert params["hourly"] == "temperature_2m,relative_humidity_2m"


def test_returns_the_answer_untouched():
    answer = {"hourly": {"time": ["2026-12-10T00:00"], "temperature_2m": [18.9]}}

    result = weather.fetch_weather(
        CISO, "2026-12-10", "2026-12-10", get=lambda url, params: answer
    )

    assert result is answer


def test_makes_one_call_to_the_archive_url():
    calls = []

    def fake_get(url, params):
        calls.append(url)
        return {}

    weather.fetch_weather(CISO, "2026-12-10", "2026-12-12", get=fake_get)

    assert calls == [weather.WEATHER_URL]
