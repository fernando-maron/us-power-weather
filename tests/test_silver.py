from datetime import UTC, datetime

import duckdb
import pytest

from us_power_weather.bronze import save_raw
from us_power_weather.silver import build_silver, build_silver_weather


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


# ---- weather ----


def weather_answer(times, temps):
    """What Open-Meteo sends: two parallel lists."""
    return {"hourly": {"time": times, "temperature_2m": temps}}


def save_weather(tmp_path, answer, area, day, hour=12):
    save_raw(
        answer,
        "open-meteo",
        area,
        fetched_at=fetched(day, hour),
        root=tmp_path / "bronze",
        key="response",
    )


def build_weather(tmp_path):
    """Build weather silver from tmp_path. Returns (area, hour, temperature) tuples."""
    path = build_silver_weather(
        bronze_dir=tmp_path / "bronze", silver_dir=tmp_path / "silver"
    )
    query = (
        "SELECT area, strftime(hour_utc, '%Y-%m-%dT%H'), temperature_c "
        f"FROM read_parquet('{path}') ORDER BY area, hour_utc"
    )
    return duckdb.sql(query).fetchall()


def test_each_time_gets_its_own_temperature(tmp_path):
    answer = weather_answer(["2026-12-10T00:00", "2026-12-10T01:00"], [18.9, 17.1])
    save_weather(tmp_path, answer, "CISO", day=11)

    result = build_weather(tmp_path)

    assert result == [("CISO", "2026-12-10T00", 18.9), ("CISO", "2026-12-10T01", 17.1)]


def test_the_latest_fetch_of_a_weather_hour_wins(tmp_path):
    times = ["2026-12-10T05:00"]
    save_weather(tmp_path, weather_answer(times, [10.0]), "CISO", day=11)
    save_weather(tmp_path, weather_answer(times, [11.5]), "CISO", day=12)

    result = build_weather(tmp_path)

    assert result == [("CISO", "2026-12-10T05", 11.5)]


def test_hours_after_the_fetch_time_are_dropped(tmp_path):
    # Fetched on 11 Dec at 12:00. The 13:00 and 14:00 hours have not happened yet.
    times = [
        "2026-12-11T11:00",
        "2026-12-11T12:00",
        "2026-12-11T13:00",
        "2026-12-11T14:00",
    ]
    save_weather(tmp_path, weather_answer(times, [1.0, 2.0, 3.0, 4.0]), "CISO", day=11)

    result = build_weather(tmp_path)

    assert [r[1] for r in result] == ["2026-12-11T11", "2026-12-11T12"]


def test_an_hour_dropped_as_future_comes_back_from_a_later_fetch(tmp_path):
    times = ["2026-12-11T13:00"]
    save_weather(tmp_path, weather_answer(times, [3.0]), "CISO", day=11)  # future then
    save_weather(tmp_path, weather_answer(times, [3.4]), "CISO", day=12)  # real now

    result = build_weather(tmp_path)

    assert result == [("CISO", "2026-12-11T13", 3.4)]


def test_areas_are_kept_apart_in_weather(tmp_path):
    times = ["2026-12-10T05:00"]
    save_weather(tmp_path, weather_answer(times, [10.0]), "CISO", day=11)
    save_weather(tmp_path, weather_answer(times, [-2.0]), "NYIS", day=11)

    result = build_weather(tmp_path)

    assert result == [("CISO", "2026-12-10T05", 10.0), ("NYIS", "2026-12-10T05", -2.0)]


def test_a_missing_temperature_stays_empty(tmp_path):
    answer = weather_answer(["2026-12-10T00:00", "2026-12-10T01:00"], [18.9, None])
    save_weather(tmp_path, answer, "CISO", day=11)

    result = build_weather(tmp_path)

    assert result[1] == ("CISO", "2026-12-10T01", None)


def test_no_weather_bronze_files_gives_a_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match="open-meteo"):
        build_silver_weather(
            bronze_dir=tmp_path / "bronze", silver_dir=tmp_path / "silver"
        )
