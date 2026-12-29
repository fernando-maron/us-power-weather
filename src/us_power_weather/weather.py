"""Fetch hourly weather for one area from the Open-Meteo archive API.

Returns the answer exactly as Open-Meteo sends it. It looks like this:
    {"latitude": 34.06, ..., "hourly_units": {"temperature_2m": "°C"},
     "hourly": {"time": ["2026-12-10T00:00", ...], "temperature_2m": [18.9, ...]}}
That is two parallel lists, not rows. Turning them into rows happens later, in
dbt staging. Bronze keeps what the API said.

Things we learned from the real API:
  - It needs no API key.
  - end_date must not be after today (UTC): it answers with an error.
  - It still returns values for hours of today that have not happened yet
    (model-filled). dbt staging drops those hours.
"""

from us_power_weather import config
from us_power_weather.http import get_json

WEATHER_URL = "https://archive-api.open-meteo.com/v1/archive"


def build_params(area, start_date, end_date):
    """The query for one area. start_date and end_date look like "2026-12-10" (UTC)."""
    return {
        "latitude": area.lat,
        "longitude": area.lon,
        "start_date": start_date,
        "end_date": end_date,
        # Open-Meteo wants several variables as one comma-separated text.
        "hourly": ",".join(config.WEATHER_VARIABLES),
        "timezone": "UTC",
    }


def fetch_weather(area, start_date, end_date, get=get_json):
    """Return the raw answer for one area between two dates (both included).

    `area` is an Area from config.py (it carries the latitude and longitude).
    There is no paging: even 30 days of hourly values fit in one answer.
    `get` is a parameter only so tests can pass a fake instead of calling the API.
    """
    return get(WEATHER_URL, build_params(area, start_date, end_date))
