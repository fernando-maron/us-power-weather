"""Fetch hourly demand (D) and day-ahead forecast (DF) from the EIA API.

Returns the rows exactly as EIA sends them. Cleaning (for example turning the
text in "value" into a number) happens later, in dbt staging.
"""

import os

from us_power_weather import config
from us_power_weather.http import get_json

EIA_URL = "https://api.eia.gov/v2/electricity/rto/region-data/data/"


def build_params(area_code, start, end, offset):
    """The query for one page. start and end look like "2026-12-14T00" (UTC)."""
    return {
        "api_key": os.environ["EIA_API_KEY"],
        "frequency": "hourly",
        "data[0]": "value",
        "facets[respondent][]": area_code,
        "facets[type][]": ["D", "DF"],  # demand and day-ahead forecast
        "start": start,
        "end": end,
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "offset": offset,
        "length": config.EIA_PAGE_SIZE,
    }


def fetch_demand(area_code, start, end, get=get_json):
    """Return all rows for one area between start and end, page by page.

    `get` is a parameter only so tests can pass a fake instead of calling EIA.
    """
    rows = []
    offset = 0

    while True:
        answer = get(EIA_URL, build_params(area_code, start, end, offset))
        page = answer["response"]["data"]
        rows.extend(page)
        if len(page) < config.EIA_PAGE_SIZE:
            break
        offset = offset + config.EIA_PAGE_SIZE

    return rows
