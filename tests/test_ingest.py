import json
from datetime import UTC, datetime

from us_power_weather import config
from us_power_weather.http import FetchError
from us_power_weather.ingest import ingest_eia, ingest_weather

NOW = datetime(2026, 12, 17, 3, 15, 0, tzinfo=UTC)


def make_fake_get(failing=(), seen=None):
    """A fake get_json: one short page per area, and FetchError for the `failing` areas."""

    def get(url, params=None):
        area = params["facets[respondent][]"]
        if seen is not None:
            seen.append(params)
        if area in failing:
            raise FetchError(f"{area} failed")
        return {"response": {"data": [{"respondent": area, "value": "1"}]}}

    return get


def test_every_area_gets_one_bronze_file(monkeypatch, tmp_path):
    monkeypatch.setenv("EIA_API_KEY", "test-key")

    failed = ingest_eia(3, now=NOW, get=make_fake_get(), root=tmp_path)

    assert failed == []
    for area in config.AREAS:
        files = list((tmp_path / "eia" / area.code).glob("*.json"))
        assert len(files) == 1
        assert json.loads(files[0].read_text())["rows"][0]["respondent"] == area.code


def test_one_failing_area_does_not_stop_the_others(monkeypatch, tmp_path):
    monkeypatch.setenv("EIA_API_KEY", "test-key")

    failed = ingest_eia(3, now=NOW, get=make_fake_get(failing=["PJM"]), root=tmp_path)

    assert failed == ["PJM"]
    assert not (tmp_path / "eia" / "PJM").exists()
    assert len(list((tmp_path / "eia" / "CISO").glob("*.json"))) == 1
    assert len(list((tmp_path / "eia" / "FPL").glob("*.json"))) == 1


def test_the_window_is_the_last_days_back(monkeypatch, tmp_path):
    monkeypatch.setenv("EIA_API_KEY", "test-key")
    seen = []

    ingest_eia(3, now=NOW, get=make_fake_get(seen=seen), root=tmp_path)

    assert seen[0]["start"] == "2026-12-14T03"
    assert seen[0]["end"] == "2026-12-17T03"


# ---- weather ----

ANSWER = {"hourly": {"time": ["2026-12-14T00:00"], "temperature_2m": [18.9]}}


def make_fake_weather_get(failing=(), seen=None):
    """A fake get_json for Open-Meteo. `failing` holds latitudes that raise FetchError."""

    def get(url, params=None):
        if seen is not None:
            seen.append(params)
        if params["latitude"] in failing:
            raise FetchError("weather failed")
        return ANSWER

    return get


def test_every_area_gets_one_weather_bronze_file(tmp_path):
    failed = ingest_weather(3, now=NOW, get=make_fake_weather_get(), root=tmp_path)

    assert failed == []
    for area in config.AREAS:
        files = list((tmp_path / "open-meteo" / area.code).glob("*.json"))
        assert len(files) == 1
        assert json.loads(files[0].read_text())["response"] == ANSWER


def test_one_failing_weather_area_does_not_stop_the_others(tmp_path):
    pjm = next(a for a in config.AREAS if a.code == "PJM")

    failed = ingest_weather(
        3, now=NOW, get=make_fake_weather_get(failing=[pjm.lat]), root=tmp_path
    )

    assert failed == ["PJM"]
    assert not (tmp_path / "open-meteo" / "PJM").exists()
    assert len(list((tmp_path / "open-meteo" / "CISO").glob("*.json"))) == 1


def test_the_weather_window_ends_today_and_starts_days_back(tmp_path):
    seen = []

    ingest_weather(3, now=NOW, get=make_fake_weather_get(seen=seen), root=tmp_path)

    assert seen[0]["start_date"] == "2026-12-14"
    assert seen[0]["end_date"] == "2026-12-17"
