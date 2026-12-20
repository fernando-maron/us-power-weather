"""Tests for explore.py. Read the test names first: they say what it promises."""

import json

import duckdb

from us_power_weather import explore


def write_bronze(data_dir):
    folder = data_dir / "bronze" / "eia" / "CISO"
    folder.mkdir(parents=True)
    content = {
        "source": "eia",
        "area": "CISO",
        "fetched_at": "2026-12-17T10:00:00+00:00",
        "rows": [
            {
                "respondent": "CISO",
                "type": "D",
                "period": "2026-12-17T08",
                "value": "100",
            }
        ],
    }
    (folder / "2026-12-17T100000Z.json").write_text(json.dumps(content))


def write_silver(data_dir):
    folder = data_dir / "silver"
    folder.mkdir(parents=True)
    duckdb.sql(
        f"COPY (SELECT 'CISO' AS area, 100.0 AS value_mwh) "
        f"TO '{folder / 'eia_demand.parquet'}' (FORMAT parquet)"
    )


def test_creates_a_view_for_each_table_that_exists(tmp_path):
    write_bronze(tmp_path)
    write_silver(tmp_path)
    con = duckdb.connect()

    created = explore.create_views(con, tmp_path)

    assert created == ["bronze_eia", "silver_eia_demand"]
    assert con.execute("SELECT count(*) FROM bronze_eia").fetchone() == (1,)
    assert con.execute("SELECT count(*) FROM silver_eia_demand").fetchone() == (1,)


def test_skips_a_table_that_does_not_exist_yet(tmp_path):
    write_bronze(tmp_path)  # no silver yet
    con = duckdb.connect()

    created = explore.create_views(con, tmp_path)

    assert created == ["bronze_eia"]


def test_bronze_view_shows_the_value_as_text_like_eia_sent_it(tmp_path):
    write_bronze(tmp_path)
    con = duckdb.connect()
    explore.create_views(con, tmp_path)

    row = con.execute(
        "SELECT area, type, period, value_text FROM bronze_eia"
    ).fetchone()

    assert row == ("CISO", "D", "2026-12-17T08", "100")


def write_warehouse(data_dir):
    con = duckdb.connect(str(data_dir / "warehouse.duckdb"))
    con.execute(
        "CREATE TABLE fct_hourly_demand AS SELECT 'CISO' AS area, 100.0 AS demand_mwh"
    )
    con.close()


def test_adds_a_gold_view_for_each_table_dbt_built(tmp_path):
    write_warehouse(tmp_path)
    con = duckdb.connect()

    created = explore.create_views(con, tmp_path)

    assert created == ["gold_fct_hourly_demand"]
    assert con.execute("SELECT count(*) FROM gold_fct_hourly_demand").fetchone() == (1,)


def test_skips_gold_when_dbt_has_not_run_yet(tmp_path):
    write_bronze(tmp_path)  # no warehouse.duckdb
    con = duckdb.connect()

    created = explore.create_views(con, tmp_path)

    assert created == ["bronze_eia"]


def test_weather_tables_get_their_views_too(tmp_path):
    folder = tmp_path / "bronze" / "open-meteo" / "CISO"
    folder.mkdir(parents=True)
    answer = {
        "hourly": {
            "time": ["2026-12-17T08:00", "2026-12-17T09:00"],
            "temperature_2m": [18.9, 17.1],
        }
    }
    content = {
        "area": "CISO",
        "fetched_at": "2026-12-17T10:00:00+00:00",
        "response": answer,
    }
    (folder / "2026-12-17T100000Z.json").write_text(json.dumps(content))
    con = duckdb.connect()

    created = explore.create_views(con, tmp_path)

    assert created == ["bronze_open_meteo"]
    rows = con.execute(
        "SELECT time_text, temperature_c FROM bronze_open_meteo ORDER BY 1"
    ).fetchall()
    assert rows == [("2026-12-17T08:00", 18.9), ("2026-12-17T09:00", 17.1)]


def test_times_are_shown_in_utc_even_if_the_computer_is_not(tmp_path):
    write_bronze(tmp_path)  # fetched at 10:00 UTC
    con = duckdb.connect()
    con.execute("SET TimeZone = 'America/Sao_Paulo'")

    explore.create_views(con, tmp_path)

    fetched_at = con.execute("SELECT fetched_at FROM bronze_eia").fetchone()[0]
    assert fetched_at.hour == 10
