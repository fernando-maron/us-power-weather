from us_power_weather import config
from us_power_weather.eia import fetch_demand


def make_fake_get(pages):
    """A fake get_json that returns the prepared pages in order and records the params."""
    seen = []
    remaining = list(pages)

    def get(url, params=None):
        seen.append(params)
        return {"response": {"data": remaining.pop(0)}}

    return get, seen


def rows(n):
    return [{"period": f"2026-12-14T{i:02d}", "value": "100"} for i in range(n)]


def test_two_pages_are_joined(monkeypatch):
    monkeypatch.setenv("EIA_API_KEY", "test-key")
    full_page = rows(config.EIA_PAGE_SIZE)
    short_page = rows(10)
    get, seen = make_fake_get([full_page, short_page])

    result = fetch_demand("PJM", "2026-12-01T00", "2026-12-14T23", get=get)

    assert len(result) == config.EIA_PAGE_SIZE + 10
    assert [p["offset"] for p in seen] == [0, config.EIA_PAGE_SIZE]


def test_one_short_page_makes_one_call(monkeypatch):
    monkeypatch.setenv("EIA_API_KEY", "test-key")
    get, seen = make_fake_get([rows(5)])

    result = fetch_demand("PJM", "2026-12-14T00", "2026-12-14T23", get=get)

    assert len(result) == 5
    assert len(seen) == 1


def test_empty_answer_gives_empty_list(monkeypatch):
    monkeypatch.setenv("EIA_API_KEY", "test-key")
    get, seen = make_fake_get([[]])

    assert fetch_demand("PJM", "2026-12-14T00", "2026-12-14T23", get=get) == []
    assert len(seen) == 1


def test_query_asks_for_the_right_area_types_and_dates(monkeypatch):
    monkeypatch.setenv("EIA_API_KEY", "test-key")
    get, seen = make_fake_get([[]])

    fetch_demand("CISO", "2026-12-01T00", "2026-12-02T23", get=get)

    params = seen[0]
    assert params["facets[respondent][]"] == "CISO"
    assert params["facets[type][]"] == ["D", "DF"]
    assert params["start"] == "2026-12-01T00"
    assert params["end"] == "2026-12-02T23"
