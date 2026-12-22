"""Tests of the dbt staging models (stg_eia_demand and stg_weather_hourly).

These are the same cases that test_silver.py checks for silver.py: staging has
to do exactly what silver does, because it replaces it. Read the test names
first, they list the rules.

A dbt run takes a few seconds, so we do not run it once per test. One bronze
folder holds every scenario, each in its own made-up area (D_LATEST, W_FUTURE
...), dbt runs ONCE on it, and every test looks at its own area. The cases that
make dbt fail get their own small run.
"""

import json
import os
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import pytest
from dbt.adapters.factory import reset_adapters
from dbt.cli.main import dbtRunner

from us_power_weather.bronze import save_raw

DBT_DIR = Path("dbt").resolve()


# ---- helpers: fake bronze files and a dbt run ----


def fetched(day, hour=12):
    return datetime(2026, 12, day, hour, 0, 0, tzinfo=UTC)


def eia_row(area, hour, value, type_="D"):
    return {
        "period": hour,
        "respondent": area,
        "type": type_,
        "value": value,
        "value-units": "megawatthours",
    }


def save_eia(bronze, rows, area, day):
    save_raw(rows, "eia", area, fetched_at=fetched(day), root=bronze)


def weather_answer(times, temps):
    """What Open-Meteo sends: two parallel lists."""
    return {"hourly": {"time": times, "temperature_2m": temps}}


def save_weather(bronze, times, temps, area, day, hour=12):
    save_raw(
        weather_answer(times, temps),
        "open-meteo",
        area,
        fetched_at=fetched(day, hour),
        root=bronze,
        key="response",
    )


def run_dbt(work, *select):
    """Run the staging models on work/bronze. The tables land in work/warehouse.duckdb."""
    os.environ["WAREHOUSE_PATH"] = str(work / "warehouse.duckdb")
    result = dbtRunner().invoke(
        [
            "run",
            "--quiet",
            "--project-dir", str(DBT_DIR),
            "--profiles-dir", str(DBT_DIR),
            "--target-path", str(work / "target"),
            "--log-path", str(work / "logs"),
            "--vars", json.dumps({"bronze_dir": str(work / "bronze")}),
            "--select", *select,
        ]
    )  # fmt: skip
    # dbt may keep its connection to the file open inside this process; this asks it
    # to let go. (query() below opens the file the same way dbt does, read and write,
    # because DuckDB refuses two different kinds of connection to one file.)
    reset_adapters()
    return result


def query(work, sql):
    connection = duckdb.connect(str(work / "warehouse.duckdb"))
    try:
        return connection.execute(sql).fetchall()
    finally:
        connection.close()


def demand(work, area):
    """(type, hour, value, is_provisional) rows of one area, oldest first."""
    return query(
        work,
        "SELECT type, strftime(hour_utc, '%Y-%m-%dT%H'), value_mwh, is_provisional "
        f"FROM stg_eia_demand WHERE area = '{area}' ORDER BY type, hour_utc",
    )


def weather(work, area):
    """(hour, temperature) rows of one area, oldest first."""
    return query(
        work,
        "SELECT strftime(hour_utc, '%Y-%m-%dT%H'), temperature_c "
        f"FROM stg_weather_hourly WHERE area = '{area}' ORDER BY hour_utc",
    )


# ---- the scenarios, built once and run through dbt once ----


@pytest.fixture(scope="module")
def work(tmp_path_factory):
    work = tmp_path_factory.mktemp("staging")
    bronze = work / "bronze"

    # demand
    save_eia(bronze, [eia_row("D_LATEST", "2026-12-10T05", "100")], "D_LATEST", day=11)
    save_eia(bronze, [eia_row("D_LATEST", "2026-12-10T05", "120")], "D_LATEST", day=12)
    save_eia(
        bronze, [eia_row("D_NUMBER", "2026-12-10T05", "26605")], "D_NUMBER", day=11
    )
    save_eia(
        bronze,
        [
            eia_row("D_APART_A", "2026-12-10T05", "1", "D"),
            eia_row("D_APART_A", "2026-12-10T05", "2", "DF"),
        ],
        "D_APART_A",
        day=11,
    )
    save_eia(bronze, [eia_row("D_APART_B", "2026-12-10T05", "3")], "D_APART_B", day=11)
    save_eia(
        bronze,
        [
            eia_row("D_PROVISIONAL", "2026-12-10T05", "1"),  # about 1.3 days old
            eia_row("D_PROVISIONAL", "2026-12-01T05", "2"),  # about 10 days old
        ],
        "D_PROVISIONAL",
        day=11,
    )

    # weather
    own = ["2026-12-10T00:00", "2026-12-10T01:00"]
    save_weather(bronze, own, [18.9, 17.1], "W_OWN", day=11)
    one = ["2026-12-10T05:00"]
    save_weather(bronze, one, [10.0], "W_LATEST", day=11)
    save_weather(bronze, one, [11.5], "W_LATEST", day=12)
    future = [
        "2026-12-11T11:00",
        "2026-12-11T12:00",
        "2026-12-11T13:00",  # fetched at 12:00: has not happened yet
        "2026-12-11T14:00",
    ]
    save_weather(bronze, future, [1.0, 2.0, 3.0, 4.0], "W_FUTURE", day=11)
    later = ["2026-12-11T13:00"]
    save_weather(bronze, later, [3.0], "W_COMEBACK", day=11)  # future then
    save_weather(bronze, later, [3.4], "W_COMEBACK", day=12)  # real now
    save_weather(bronze, one, [10.0], "W_APART_A", day=11)
    save_weather(bronze, one, [-2.0], "W_APART_B", day=11)
    save_weather(bronze, own, [18.9, None], "W_MISSING", day=11)

    result = run_dbt(work, "stg_eia_demand", "stg_weather_hourly")
    assert result.success, result.exception
    return work


# ---- demand ----


def test_the_latest_fetch_of_an_hour_wins(work):
    assert demand(work, "D_LATEST") == [("D", "2026-12-10T05", 120.0, True)]


def test_value_becomes_a_number(work):
    value_type = query(
        work, "SELECT typeof(value_mwh) FROM stg_eia_demand WHERE area = 'D_NUMBER'"
    )
    assert value_type == [("DOUBLE",)]
    assert demand(work, "D_NUMBER")[0][2] == 26605.0


def test_areas_and_types_are_kept_apart(work):
    assert [(r[0], r[2]) for r in demand(work, "D_APART_A")] == [
        ("D", 1.0),
        ("DF", 2.0),
    ]
    assert [(r[0], r[2]) for r in demand(work, "D_APART_B")] == [("D", 3.0)]


def test_recent_hours_are_provisional_and_old_ones_are_not(work):
    result = demand(work, "D_PROVISIONAL")
    assert [(r[1], r[3]) for r in result] == [
        ("2026-12-01T05", False),
        ("2026-12-10T05", True),
    ]


def test_building_twice_gives_the_same_result(work):
    before = query(work, "SELECT * FROM stg_eia_demand ORDER BY ALL")
    result = run_dbt(work, "stg_eia_demand")
    assert result.success
    assert query(work, "SELECT * FROM stg_eia_demand ORDER BY ALL") == before


def test_a_value_that_is_not_a_number_fails_the_build(tmp_path):
    save_eia(
        tmp_path / "bronze", [eia_row("CISO", "2026-12-10T05", "abc")], "CISO", day=11
    )

    result = run_dbt(tmp_path, "stg_eia_demand")

    assert not result.success


def test_no_bronze_files_gives_a_clear_error(tmp_path):
    result = run_dbt(tmp_path, "stg_eia_demand")

    assert not result.success
    assert "No files found" in str(result.result.results[0].message)


# ---- weather ----


def test_each_time_gets_its_own_temperature(work):
    assert weather(work, "W_OWN") == [("2026-12-10T00", 18.9), ("2026-12-10T01", 17.1)]


def test_the_latest_fetch_of_a_weather_hour_wins(work):
    assert weather(work, "W_LATEST") == [("2026-12-10T05", 11.5)]


def test_hours_after_the_fetch_time_are_dropped(work):
    assert [r[0] for r in weather(work, "W_FUTURE")] == [
        "2026-12-11T11",
        "2026-12-11T12",
    ]


def test_an_hour_dropped_as_future_comes_back_from_a_later_fetch(work):
    assert weather(work, "W_COMEBACK") == [("2026-12-11T13", 3.4)]


def test_areas_are_kept_apart_in_weather(work):
    assert weather(work, "W_APART_A") == [("2026-12-10T05", 10.0)]
    assert weather(work, "W_APART_B") == [("2026-12-10T05", -2.0)]


def test_a_missing_temperature_stays_empty(work):
    assert weather(work, "W_MISSING")[1] == ("2026-12-10T01", None)


def test_no_weather_bronze_files_gives_a_clear_error(tmp_path):
    result = run_dbt(tmp_path, "stg_weather_hourly")

    assert not result.success
    assert "No files found" in str(result.result.results[0].message)
