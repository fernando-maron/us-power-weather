"""Connect the pieces: for each area, fetch demand from EIA and save it to bronze.

Run it from the project folder:
    uv run python -m us_power_weather.ingest            # last 3 days (the daily load)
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

    failed = ingest_eia(args.days)
    if failed:
        log.error("Failed areas: %s", ", ".join(failed))
        sys.exit(1)  # a non-zero exit code tells a scheduler the run failed


if __name__ == "__main__":
    main()
