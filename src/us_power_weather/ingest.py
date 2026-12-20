"""Connect the pieces: for each area, fetch EIA demand and Open-Meteo weather, save both to bronze.

Run it from the project folder:
    uv run python -m us_power_weather.ingest            # last 4 days (the daily load), EIA and weather
    uv run python -m us_power_weather.ingest --days 30  # last 30 days (the weekly load)
"""

import argparse
import logging
import sys
from datetime import UTC, datetime, timedelta

from dotenv import load_dotenv

from us_power_weather import config
from us_power_weather.bronze import save_raw
from us_power_weather.eia import fetch_demand
from us_power_weather.http import FetchError, get_json
from us_power_weather.weather import fetch_weather

log = logging.getLogger(__name__)


def ingest_eia(days_back, now=None, get=get_json, root=config.BRONZE_DIR):
    """Fetch the last `days_back` days of demand for every area and save each to bronze.

    One area failing does not stop the others. Returns the codes of the areas
    that failed (an empty list means everything worked).

    now, get and root are parameters only so tests can fake the time, the
    API and the folder.
    """
    if now is None:
        now = datetime.now(UTC)

    # EIA wants hours written like "2026-12-14T06" (UTC).
    start = f"{now - timedelta(days=days_back):%Y-%m-%dT%H}"
    end = f"{now:%Y-%m-%dT%H}"

    failed = []
    for area in config.AREAS:
        try:
            rows = fetch_demand(area.code, start, end, get=get)
        except FetchError as error:
            # The error text has the URL without the key, so it is safe to log.
            log.error("%s: giving up (%s)", area.code, error)
            failed.append(area.code)
            continue  # go on with the next area

        path = save_raw(rows, "eia", area.code, fetched_at=now, root=root)
        log.info("%s: %d rows saved to %s", area.code, len(rows), path)

    return failed


def ingest_weather(days_back, now=None, get=get_json, root=config.BRONZE_DIR):
    """Fetch the last `days_back` days of weather for every area and save each to bronze.

    Same rules as ingest_eia: one area failing does not stop the others, and the
    function returns the codes of the areas that failed.

    Open-Meteo wants dates (not hours), in UTC. The end date is today: the archive
    refuses a date after today.
    """
    if now is None:
        now = datetime.now(UTC)

    start_date = f"{now - timedelta(days=days_back):%Y-%m-%d}"
    end_date = f"{now:%Y-%m-%d}"

    failed = []
    for area in config.AREAS:
        try:
            answer = fetch_weather(area, start_date, end_date, get=get)
        except FetchError as error:
            log.error("%s weather: giving up (%s)", area.code, error)
            failed.append(area.code)
            continue

        # The whole answer is saved untouched, under the name "response".
        path = save_raw(
            answer, "open-meteo", area.code, fetched_at=now, root=root, key="response"
        )
        log.info("%s weather: saved to %s", area.code, path)

    return failed


def main():
    load_dotenv()  # reads EIA_API_KEY from the .env file
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )

    parser = argparse.ArgumentParser(description="Fetch EIA demand into bronze.")
    parser.add_argument(
        "--days",
        type=int,
        default=config.DAILY_REFETCH_DAYS,
        help="how many days back to fetch (default: %(default)s)",
    )
    args = parser.parse_args()

    # Both sources always run, even if the first had failures.
    failed_eia = ingest_eia(args.days)
    failed_weather = ingest_weather(args.days)
    if failed_eia:
        log.error("EIA failed areas: %s", ", ".join(failed_eia))
    if failed_weather:
        log.error("Weather failed areas: %s", ", ".join(failed_weather))
    if failed_eia or failed_weather:
        sys.exit(1)  # a non-zero exit code tells a scheduler the run failed


if __name__ == "__main__":
    main()
