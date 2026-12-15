"""Source check: poll the EIA and Open-Meteo APIs and save every raw response.

THROWAWAY SPIKE. The goal is to learn how the sources behave, not to build the
real pipeline. We save each response as-is, with the time we fetched it, so we
can compare snapshots later and answer questions like:
  - How late do new hours show up?
  - Do hours we already saw get revised (changed values)?
  - How many days late is the Open-Meteo archive?
  - Do the archive and the forecast API agree on the same hour?

Run it from the project root:
    uv run python spikes/source_check/poll.py            # polls now, then every hour
    uv run python spikes/source_check/poll.py --once     # one snapshot, then stop

Stop it with Ctrl+C. It is fine to stop and restart it whenever you like: the
snapshots simply have gaps while the PC was off, and each snapshot still has its
own fetch time.
"""

import argparse
import json
import os
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

import requests
from dotenv import load_dotenv

# ---------------------------------------------------------------------------
# Settings. To cover another area later you only add a line to AREAS.
# ---------------------------------------------------------------------------

# EIA balancing-authority code -> (main city, latitude, longitude)
AREAS = {
    "CISO": ("Los Angeles", 34.05, -118.24),
    "ERCO": ("Dallas", 32.78, -96.80),
    "NYIS": ("New York City", 40.71, -74.01),
    "FPL": ("Miami", 25.76, -80.19),
    "PJM": ("Philadelphia", 39.95, -75.17),
}

# EIA data types: D = demand, DF = day-ahead demand forecast.
EIA_TYPES = ["D", "DF"]

# How many days back each snapshot asks for. EIA uses a long window on purpose:
# one fetch then covers hours of every age, so we can see how old an hour can be
# and still get revised. Weather keeps the short window.
EIA_DAYS_BACK = 60
WEATHER_DAYS_BACK = 3
EIA_PAGE_SIZE = 5000  # the maximum rows EIA returns per call
POLL_EVERY_SECONDS = 3600  # one snapshot per hour while the script runs
TIMEOUT_SECONDS = 30  # give up on a call that takes longer than this

EIA_URL = "https://api.eia.gov/v2/electricity/rto/region-data/data/"
ARCHIVE_URL = "https://archive-api.open-meteo.com/v1/archive"
FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

# Saved next to this script, in a folder that .gitignore already excludes.
DATA_DIR = Path(__file__).parent / "data"


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def save_json(folder: Path, name: str, payload: dict) -> None:
    """Write one raw response to disk, exactly as the API sent it."""
    (folder / f"{name}.json").write_text(json.dumps(payload))


def fetch(url: str, params: dict) -> dict:
    """Call an API and return the parsed JSON. Raises on HTTP errors."""
    response = requests.get(url, params=params, timeout=TIMEOUT_SECONDS)
    response.raise_for_status()
    return response.json()


def fetch_eia(api_key: str, start: datetime, end: datetime) -> dict:
    """All EIA rows for all areas and both data types, across as many pages as needed.

    requests turns a list value into repeated keys, which is the format EIA
    wants: facets[respondent][]=CISO&facets[respondent][]=ERCO&...

    EIA returns at most EIA_PAGE_SIZE rows per call. We ask for page after page
    (offset 0, 5000, 10000, ...) until we have `total` rows, then return one
    response with all rows together, in the same shape as a single page.
    """
    params = {
        "api_key": api_key,
        "frequency": "hourly",
        "data[0]": "value",
        "facets[respondent][]": list(AREAS),
        "facets[type][]": EIA_TYPES,
        "start": start.strftime("%Y-%m-%dT%H"),  # EIA wants YYYY-MM-DDTHH, in UTC
        "end": end.strftime("%Y-%m-%dT%H"),
        "sort[0][column]": "period",
        "sort[0][direction]": "asc",
        "length": EIA_PAGE_SIZE,
    }
    result = fetch(EIA_URL, {**params, "offset": 0})
    total = int(result["response"]["total"])
    while len(result["response"]["data"]) < total:
        offset = len(result["response"]["data"])
        page = fetch(EIA_URL, {**params, "offset": offset})
        rows = page["response"]["data"]
        if not rows:
            break  # safety: never loop forever if EIA stops returning rows
        result["response"]["data"].extend(rows)
    return result


def weather_params(latitude: float, longitude: float) -> dict:
    """Parameters shared by both Open-Meteo APIs. timezone=UTC keeps all times in UTC."""
    return {
        "latitude": latitude,
        "longitude": longitude,
        "hourly": "temperature_2m",
        "timezone": "UTC",
    }


# ---------------------------------------------------------------------------
# One snapshot
# ---------------------------------------------------------------------------


def take_snapshot(api_key: str) -> None:
    now = datetime.now(UTC)
    eia_start = now - timedelta(days=EIA_DAYS_BACK)
    weather_start = now - timedelta(days=WEATHER_DAYS_BACK)

    # One folder per snapshot, named after the fetch time (UTC).
    folder = DATA_DIR / now.strftime("%Y-%m-%dT%H%M%SZ")
    folder.mkdir(parents=True, exist_ok=True)
    print(f"[{now:%Y-%m-%d %H:%M} UTC] snapshot -> {folder.name}")

    # --- EIA: one call covers every area. ---
    try:
        eia = fetch_eia(api_key, eia_start, now)
        save_json(folder, "eia", eia)
        total = int(eia["response"]["total"])
        rows = len(eia["response"]["data"])
        print(f"  EIA: {rows} rows (total available: {total})")
        if rows < total:
            print("  EIA: WARNING, got fewer rows than the total.")
    except Exception as error:
        # One failed call must not stop the others (or the hourly loop).
        print(f"  EIA: FAILED -> {error}")

    # --- Open-Meteo: one call per city, to both the archive and the forecast API. ---
    for code, (city, latitude, longitude) in AREAS.items():
        # Archive: the "official" history. Recent days may still be empty (null).
        try:
            params = weather_params(latitude, longitude)
            params["start_date"] = weather_start.strftime("%Y-%m-%d")
            params["end_date"] = now.strftime("%Y-%m-%d")
            save_json(folder, f"archive_{code}", fetch(ARCHIVE_URL, params))
            print(f"  archive {code} ({city}): ok")
        except Exception as error:
            print(f"  archive {code} ({city}): FAILED -> {error}")

        # Forecast API with past_days: can cover the most recent days.
        try:
            params = weather_params(latitude, longitude)
            params["past_days"] = WEATHER_DAYS_BACK
            params["forecast_days"] = 1
            save_json(folder, f"forecast_{code}", fetch(FORECAST_URL, params))
            print(f"  forecast {code} ({city}): ok")
        except Exception as error:
            print(f"  forecast {code} ({city}): FAILED -> {error}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument(
        "--once", action="store_true", help="take one snapshot and stop"
    )
    args = parser.parse_args()

    # Reads the .env file in the project root and puts its values into the environment.
    load_dotenv()
    api_key = os.environ.get("EIA_API_KEY")
    if not api_key:
        raise SystemExit(
            "EIA_API_KEY is missing. Put it in the .env file in the project root."
        )

    while True:
        take_snapshot(api_key)
        if args.once:
            break
        print(
            f"  next snapshot in {POLL_EVERY_SECONDS // 60} minutes (Ctrl+C to stop)\n"
        )
        time.sleep(POLL_EVERY_SECONDS)


if __name__ == "__main__":
    main()
