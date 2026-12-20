"""Build the silver table of EIA demand from the bronze files.

Bronze keeps every fetch, so the same hour can appear many times (EIA revises
recent hours). Silver keeps ONE row per area, type and hour: the one from the
latest fetch. It also turns the text in "value" into a number.

We rebuild silver from scratch every time. It is small and this way running it
twice always gives the same result. We will change that if the data grows.

Weather has its own function below (build_silver_weather), with the same idea.

Run it from the project folder (builds both):
    uv run python -m us_power_weather.silver
"""

import logging

import duckdb

from us_power_weather import config

log = logging.getLogger(__name__)

# The SQL, in steps. Read it from the inside out:
#   1. raw    : read every bronze file, one row per file, with the list of rows inside.
#   2. rows   : "unnest" the list, so we get one row per hour per fetch.
#   3. typed  : give the columns proper types (text -> number, text -> timestamp).
#   4. final  : keep the latest fetch of each hour and flag provisional hours.
SQL = """
COPY (
    WITH raw AS (
        SELECT fetched_at, unnest(rows) AS r
        FROM read_json_auto('{bronze_glob}')
    ),
    typed AS (
        SELECT
            r.respondent                                AS area,
            r.type                                      AS type,
            strptime(r.period, '%Y-%m-%dT%H')           AS hour_utc,
            CAST(r.value AS DOUBLE)                     AS value_mwh,
            CAST(fetched_at AS TIMESTAMP)               AS fetched_at
        FROM raw
    )
    SELECT
        area,
        type,
        hour_utc,
        value_mwh,
        fetched_at,
        (fetched_at - hour_utc) < INTERVAL '{provisional_days} days' AS is_provisional
    FROM typed
    QUALIFY row_number() OVER (
        PARTITION BY area, type, hour_utc ORDER BY fetched_at DESC
    ) = 1
    ORDER BY area, type, hour_utc
) TO '{output}' (FORMAT parquet)
"""


def build_silver(
    bronze_dir=config.BRONZE_DIR,
    silver_dir=config.SILVER_DIR,
    provisional_days=config.PROVISIONAL_DAYS,
):
    """Read all EIA bronze files and write data/silver/eia_demand.parquet.

    Returns the path of the file. bronze_dir and silver_dir are parameters only
    so tests can use temporary folders.
    """
    if not list(bronze_dir.glob("eia/*/*.json")):
        raise FileNotFoundError(f"No bronze files found in {bronze_dir}/eia")

    silver_dir.mkdir(parents=True, exist_ok=True)
    output = silver_dir / "eia_demand.parquet"
    # Same idea as in bronze: write to a temporary file, then rename it.
    temp_output = silver_dir / "eia_demand.parquet.tmp"

    connection = duckdb.connect()  # a database that lives only in memory
    # Timestamps are compared in UTC, whatever the time zone of this computer.
    connection.execute("SET TimeZone = 'UTC'")
    connection.execute(
        SQL.format(
            bronze_glob=bronze_dir / "eia" / "*" / "*.json",
            provisional_days=int(provisional_days),
            output=temp_output,
        )
    )
    temp_output.replace(output)

    count = connection.execute(
        f"SELECT count(*) FROM read_parquet('{output}')"
    ).fetchone()[0]
    log.info("silver: %d rows written to %s", count, output)
    return output


# Weather. Open-Meteo answers with two parallel lists (hourly.time and
# hourly.temperature_2m): the n-th time goes with the n-th temperature.
#   1. raw    : read every weather bronze file; keep the two lists.
#   2. hours  : two unnest() in one SELECT go in lockstep, so we get one row
#               per hour with its time AND its temperature.
#   3. typed  : text time -> timestamp, value -> number.
#   4. final  : drop hours that have not started yet at the fetch time (the
#               archive fills them with model values), then keep the latest
#               fetch of each hour.
WEATHER_SQL = """
COPY (
    WITH raw AS (
        SELECT area, CAST(fetched_at AS TIMESTAMP) AS fetched_at, response.hourly AS h
        FROM read_json_auto('{bronze_glob}')
    ),
    hours AS (
        SELECT area, fetched_at, unnest(h.time) AS time_text, unnest(h.temperature_2m) AS temp
        FROM raw
    ),
    typed AS (
        SELECT
            area,
            strptime(time_text, '%Y-%m-%dT%H:%M')  AS hour_utc,
            CAST(temp AS DOUBLE)                   AS temperature_c,
            fetched_at
        FROM hours
    )
    SELECT area, hour_utc, temperature_c, fetched_at
    FROM typed
    WHERE hour_utc <= fetched_at
    QUALIFY row_number() OVER (
        PARTITION BY area, hour_utc ORDER BY fetched_at DESC
    ) = 1
    ORDER BY area, hour_utc
) TO '{output}' (FORMAT parquet)
"""


def build_silver_weather(bronze_dir=config.BRONZE_DIR, silver_dir=config.SILVER_DIR):
    """Read all Open-Meteo bronze files and write data/silver/weather_hourly.parquet.

    One row per area and hour: the temperature in degrees Celsius, from the
    latest fetch. Hours that had not started yet when we fetched are dropped.
    Returns the path of the file.
    """
    if not list(bronze_dir.glob("open-meteo/*/*.json")):
        raise FileNotFoundError(f"No bronze files found in {bronze_dir}/open-meteo")

    silver_dir.mkdir(parents=True, exist_ok=True)
    output = silver_dir / "weather_hourly.parquet"
    temp_output = silver_dir / "weather_hourly.parquet.tmp"

    connection = duckdb.connect()
    connection.execute("SET TimeZone = 'UTC'")
    connection.execute(
        WEATHER_SQL.format(
            bronze_glob=bronze_dir / "open-meteo" / "*" / "*.json",
            output=temp_output,
        )
    )
    temp_output.replace(output)

    count = connection.execute(
        f"SELECT count(*) FROM read_parquet('{output}')"
    ).fetchone()[0]
    log.info("silver weather: %d rows written to %s", count, output)
    return output


def main():
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s"
    )
    build_silver()
    build_silver_weather()


if __name__ == "__main__":
    main()
