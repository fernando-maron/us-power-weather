"""Settings of the pipeline: which areas we cover and how we call the APIs.

Everything that is a choice (not logic) lives here, so changing the pipeline
means editing this file. The API key is NOT here: it stays in .env.
"""

from dataclasses import dataclass
from pathlib import Path

# Where the local lake lives. Git ignores this folder (see .gitignore).
BRONZE_DIR = Path("data/bronze")
SILVER_DIR = Path("data/silver")


@dataclass(frozen=True)
class Area:
    """One electricity area (EIA calls it a "respondent") and its weather city."""

    code: str  # EIA respondent code, for example "CISO"
    city: str  # the city whose weather stands for the area
    lat: float  # latitude of that city
    lon: float  # longitude of that city


# To cover a new area, add one line here. Nothing else needs to change.
AREAS = [
    Area("CISO", "Los Angeles", 34.05, -118.24),
    Area("ERCO", "Dallas", 32.78, -96.80),
    Area("NYIS", "New York City", 40.71, -74.01),
    Area("FPL", "Miami", 25.76, -80.19),
    Area("PJM", "Philadelphia", 39.95, -75.17),
]

# How far back each load looks (decision 2f, source check of 2026-12-16).
# EIA revises recent hours, so the daily load looks back a bit MORE than PROVISIONAL_DAYS.
# Then every hour is fetched once more after it turned 3 days old, and becomes final.
DAILY_REFETCH_DAYS = 4
WEEKLY_REFETCH_DAYS = 30  # safety net: a weekly load re-fetches 30 days
PROVISIONAL_DAYS = 3  # hours younger than this are flagged as provisional

# How we call the APIs (the source check showed frequent timeouts).
REQUEST_TIMEOUT_SECONDS = 60  # give up on one try after this many seconds
MAX_TRIES = 5  # tries per call, including the first one
RETRY_WAIT_SECONDS = 2  # wait before the 2nd try, doubled each time: 2, 4, 8, 16
EIA_PAGE_SIZE = 5000  # EIA returns at most 5000 rows per call

# Weather from Open-Meteo. Hourly variables to ask for (names are Open-Meteo's).
# temperature_2m = air temperature 2 metres above ground, in degrees Celsius.
WEATHER_VARIABLES = ["temperature_2m"]
