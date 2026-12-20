import json
from datetime import UTC, datetime

from us_power_weather.bronze import save_raw

ROWS = [{"period": "2026-12-14T06", "value": "13091"}]
FETCHED = datetime(2026, 12, 17, 3, 15, 0, tzinfo=UTC)


def test_file_is_named_with_the_fetch_time(tmp_path):
    path = save_raw(ROWS, "eia", "CISO", fetched_at=FETCHED, root=tmp_path)

    assert path == tmp_path / "eia" / "CISO" / "2026-12-17T031500Z.json"
    assert path.exists()


def test_rows_are_saved_exactly_as_received(tmp_path):
    path = save_raw(ROWS, "eia", "CISO", fetched_at=FETCHED, root=tmp_path)

    content = json.loads(path.read_text())
    assert content["rows"] == ROWS
    assert content["source"] == "eia"
    assert content["area"] == "CISO"
    assert content["fetched_at"] == "2026-12-17T03:15:00+00:00"


def test_a_second_fetch_makes_a_new_file_and_keeps_the_old_one(tmp_path):
    later = datetime(2026, 12, 17, 8, 15, 0, tzinfo=UTC)

    first = save_raw(ROWS, "eia", "CISO", fetched_at=FETCHED, root=tmp_path)
    second = save_raw(ROWS, "eia", "CISO", fetched_at=later, root=tmp_path)

    assert first != second
    assert first.exists()
    assert second.exists()


def test_no_temporary_file_is_left_behind(tmp_path):
    save_raw(ROWS, "eia", "CISO", fetched_at=FETCHED, root=tmp_path)

    files = [p.name for p in (tmp_path / "eia" / "CISO").iterdir()]
    assert files == ["2026-12-17T031500Z.json"]


def test_the_data_can_be_saved_under_another_name(tmp_path):
    answer = {"hourly": {"time": ["2026-12-14T00:00"]}}

    path = save_raw(
        answer, "open-meteo", "CISO", fetched_at=FETCHED, root=tmp_path, key="response"
    )

    content = json.loads(path.read_text())
    assert content["response"] == answer
    assert "rows" not in content
