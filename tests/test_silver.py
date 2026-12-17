from datetime import UTC, datetime

import duckdb
import pytest

from us_power_weather.bronze import save_raw
from us_power_weather.silver import build_silver


def row(area, hour, value, type_="D"):
    return {
        "period": hour,
        "respondent": area,
        "type": type_,
        "value": value,
        "value-units": "megawatthours",
    }


def fetched(day, hour=12):
    return datetime(2026, 12, day, hour, 0, 0, tzinfo=UTC)


def build(tmp_path):
    """Build silver from the bronze files in tmp_path. Returns the rows as tuples."""
    path = build_silver(bronze_dir=tmp_path / "bronze", silver_dir=tmp_path / "silver")
    query = (
        "SELECT area, type, strftime(hour_utc, '%Y-%m-%dT%H'), value_mwh, is_provisional "
        f"FROM read_parquet('{path}') ORDER BY area, type, hour_utc"
    )
    return duckdb.sql(query).fetchall()


def save(tmp_path, rows, area, day):
    save_raw(rows, "eia", area, fetched_at=fetched(day), root=tmp_path / "bronze")


def test_the_latest_fetch_of_an_hour_wins(tmp_path):
    save(tmp_path, [row("CISO", "2026-12-10T05", "100")], "CISO", day=11)
    save(tmp_path, [row("CISO", "2026-12-10T05", "120")], "CISO", day=12)

    result = build(tmp_path)

    assert len(result) == 1
    assert result[0][3] == 120.0  # the revised value, not the first one


def test_value_becomes_a_number(tmp_path):
    save(tmp_path, [row("CISO", "2026-12-10T05", "26605")], "CISO", day=11)

    value = build(tmp_path)[0][3]

    assert isinstance(value, float)
    assert value == 26605.0


def test_a_value_that_is_not_a_number_fails_the_build(tmp_path):
    save(tmp_path, [row("CISO", "2026-12-10T05", "abc")], "CISO", day=11)

    with pytest.raises(duckdb.Error):
        build(tmp_path)


def test_areas_and_types_are_kept_apart(tmp_path):
    save(
        tmp_path,
        [
            row("CISO", "2026-12-10T05", "1", "D"),
            row("CISO", "2026-12-10T05", "2", "DF"),
        ],
        "CISO",
        day=11,
    )
    save(tmp_path, [row("PJM", "2026-12-10T05", "3")], "PJM", day=11)

    result = build(tmp_path)

    assert [(r[0], r[1], r[3]) for r in result] == [
        ("CISO", "D", 1.0),
        ("CISO", "DF", 2.0),
        ("PJM", "D", 3.0),
    ]


def test_recent_hours_are_provisional_and_old_ones_are_not(tmp_path):
    save(
        tmp_path,
        [
            row("CISO", "2026-12-10T05", "1"),  # about 1.3 days old at the fetch
            row("CISO", "2026-12-01T05", "2"),  # about 10 days old at the fetch
        ],
        "CISO",
        day=11,
    )

    result = build(tmp_path)

    assert [(r[2], r[4]) for r in result] == [
        ("2026-12-01T05", False),
        ("2026-12-10T05", True),
    ]


def test_building_twice_gives_the_same_result(tmp_path):
    save(tmp_path, [row("CISO", "2026-12-10T05", "100")], "CISO", day=11)

    assert build(tmp_path) == build(tmp_path)


def test_no_bronze_files_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        build_silver(bronze_dir=tmp_path / "bronze", silver_dir=tmp_path / "silver")
