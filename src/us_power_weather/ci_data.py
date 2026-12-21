"""Tiny fake data so CI can run dbt without the internet or an API key.

It writes fake bronze files, then builds silver from them with the real code,
so the dbt models see exactly the shape they see in real life.

Everything goes into data/ci/ by default, never into data/bronze or data/silver,
so your real data is safe. Run it with: uv run python -m us_power_weather.ci_data
"""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from us_power_weather.bronze import save_raw
from us_power_weather.silver import build_silver, build_silver_weather

log = logging.getLogger(__name__)

CI_DIR = Path("data/ci")
AREA_CODES = ["CISO", "PJM"]  # two areas are enough to test the grain
HOURS = 48
FIRST_HOUR = datetime(2026, 12, 8, 0, tzinfo=UTC)
FETCHED_AT = datetime(2026, 12, 10, 12, tzinfo=UTC)  # after every fake hour


def fake_hours():
    return [FIRST_HOUR + timedelta(hours=i) for i in range(HOURS)]


def eia_rows(area_code):
    """What EIA sends: one row per hour for demand (D) and for the forecast (DF)."""
    rows = []
    for i, hour in enumerate(fake_hours()):
        for type_, value in (("D", 1000 + i), ("DF", 1010 + i)):
            rows.append(
                {
                    "period": hour.strftime("%Y-%m-%dT%H"),
                    "respondent": area_code,
                    "type": type_,
                    "value": str(value),  # EIA sends numbers as text
                    "value-units": "megawatthours",
                }
            )
    return rows


def weather_answer():
    """What Open-Meteo sends: two parallel lists."""
    hours = fake_hours()
    return {
        "hourly": {
            "time": [h.strftime("%Y-%m-%dT%H:%M") for h in hours],
            "temperature_2m": [10.0 + i / 10 for i in range(HOURS)],
        }
    }


def build_ci_data(ci_dir=CI_DIR):
    """Write the fake bronze files and build silver. Returns the silver folder."""
    bronze_dir = ci_dir / "bronze"
    silver_dir = ci_dir / "silver"
    for code in AREA_CODES:
        save_raw(eia_rows(code), "eia", code, fetched_at=FETCHED_AT, root=bronze_dir)
        save_raw(
            weather_answer(),
            "open-meteo",
            code,
            fetched_at=FETCHED_AT,
            root=bronze_dir,
            key="response",
        )
    build_silver(bronze_dir=bronze_dir, silver_dir=silver_dir)
    build_silver_weather(bronze_dir=bronze_dir, silver_dir=silver_dir)
    return silver_dir


def main():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    log.info("fake data ready in %s", build_ci_data())


if __name__ == "__main__":
    main()
