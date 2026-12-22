"""Running the pipeline again must not change the gold tables.

Why it matters: a scheduler repeats work (a retry, a missed day, the daily
run re-fetching the last 4 days). That is only safe if repeating gives the
same answer. This is called being idempotent.

Two cases, both on the tiny fake data from ci_data.py:
  1. dbt runs twice on the same bronze files.
  2. The same hours are fetched AGAIN (new bronze files, same content, a few
     hours later, like the next daily run) and dbt runs again.

One module-scoped fixture does all the runs; each test compares two snapshots.
"""

import json
import os
from datetime import timedelta
from pathlib import Path

import duckdb
import pytest
from dbt.adapters.factory import reset_adapters
from dbt.cli.main import dbtRunner

from us_power_weather.bronze import save_raw
from us_power_weather.ci_data import (
    AREA_CODES,
    FETCHED_AT,
    build_ci_data,
    eia_rows,
    weather_answer,
)

DBT_DIR = Path("dbt").resolve()

GOLD_TABLES = [
    "fct_hourly_demand",
    "fct_hourly_weather",
    "dim_region",
    "dim_date",
    "dim_hour",
    "mart_demand_vs_weather",
]


def dbt_build(work):
    """Run dbt build (seeds, models, checks) on work/bronze into work/warehouse.duckdb."""
    os.environ["WAREHOUSE_PATH"] = str(work / "warehouse.duckdb")
    result = dbtRunner().invoke(
        [
            "build",
            "--quiet",
            "--project-dir", str(DBT_DIR),
            "--profiles-dir", str(DBT_DIR),
            "--target-path", str(work / "target"),
            "--log-path", str(work / "logs"),
            "--vars", json.dumps({"bronze_dir": str(work / "bronze")}),
        ]
    )  # fmt: skip
    reset_adapters()  # let go of the DuckDB file so we can open it
    assert result.success


def snapshot(work):
    """Every row of every gold table, in a fixed order, so two snapshots can be compared."""
    connection = duckdb.connect(str(work / "warehouse.duckdb"))
    try:
        return {
            table: connection.execute(f"SELECT * FROM {table} ORDER BY ALL").fetchall()
            for table in GOLD_TABLES
        }
    finally:
        connection.close()


def fetch_again(work, hours_later):
    """Save the same fake data again, as if fetched `hours_later` hours after the first time."""
    later = FETCHED_AT + timedelta(hours=hours_later)
    for code in AREA_CODES:
        save_raw(eia_rows(code), "eia", code, fetched_at=later, root=work / "bronze")
        save_raw(
            weather_answer(),
            "open-meteo",
            code,
            fetched_at=later,
            root=work / "bronze",
            key="response",
        )


@pytest.fixture(scope="module")
def snapshots(tmp_path_factory):
    work = tmp_path_factory.mktemp("idempotent")
    build_ci_data(work)  # fake bronze in work/bronze

    dbt_build(work)
    first = snapshot(work)

    dbt_build(work)  # same bronze files, second run
    second = snapshot(work)

    fetch_again(work, hours_later=6)  # new bronze files, same content
    dbt_build(work)
    after_refetch = snapshot(work)

    return first, second, after_refetch


def test_the_first_run_fills_the_gold_tables(snapshots):
    first, _, _ = snapshots

    assert all(len(rows) > 0 for rows in first.values())


def test_running_dbt_twice_gives_identical_gold_tables(snapshots):
    first, second, _ = snapshots

    assert second == first


def test_fetching_the_same_hours_again_gives_identical_gold_tables(snapshots):
    first, _, after_refetch = snapshots

    assert after_refetch == first
