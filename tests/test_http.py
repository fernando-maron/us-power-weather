import logging

import pytest
import requests

from us_power_weather import config
from us_power_weather.http import FetchError, get_json

URL = "https://example.test/data"
SECRET = "SECRET-KEY-123"


class FakeResponse:
    """Stands in for the object requests.get returns."""

    def __init__(self, status_code=200, data=None):
        self.status_code = status_code
        self._data = data or {}

    def json(self):
        return self._data


def fake_get(monkeypatch, outcomes):
    """Make requests.get return (or raise) the outcomes in order. Returns the list of calls."""
    calls = []
    remaining = list(outcomes)

    def get(url, params=None, timeout=None):
        calls.append(url)
        outcome = remaining.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr("us_power_weather.http.requests.get", get)
    return calls


def test_returns_json_on_first_try(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(200, {"ok": 1})])
    assert get_json(URL, sleep=lambda s: None) == {"ok": 1}
    assert len(calls) == 1


def test_retries_a_timeout_then_succeeds(monkeypatch):
    fake_get(monkeypatch, [requests.Timeout(), FakeResponse(200, {"ok": 1})])
    waits = []
    assert get_json(URL, sleep=waits.append) == {"ok": 1}
    assert waits == [2]


def test_gives_up_after_max_tries_with_growing_waits(monkeypatch):
    calls = fake_get(monkeypatch, [requests.Timeout()] * config.MAX_TRIES)
    waits = []
    with pytest.raises(FetchError):
        get_json(URL, sleep=waits.append)
    assert len(calls) == config.MAX_TRIES
    assert waits == [2, 4, 8, 16]


def test_retries_a_503(monkeypatch):
    fake_get(monkeypatch, [FakeResponse(503), FakeResponse(200, {"ok": 1})])
    assert get_json(URL, sleep=lambda s: None) == {"ok": 1}


def test_does_not_retry_a_404(monkeypatch):
    calls = fake_get(monkeypatch, [FakeResponse(404)])
    with pytest.raises(FetchError):
        get_json(URL, sleep=lambda s: None)
    assert len(calls) == 1


def test_key_never_appears_in_errors_or_logs(monkeypatch, caplog):
    # A connection error whose text contains the key, like the real ones do.
    leaky = requests.ConnectionError(
        f"Max retries exceeded with url: /data?api_key={SECRET}"
    )
    fake_get(monkeypatch, [leaky] * config.MAX_TRIES)
    with caplog.at_level(logging.DEBUG), pytest.raises(FetchError) as info:
        get_json(URL, params={"api_key": SECRET}, sleep=lambda s: None)
    assert SECRET not in str(info.value)
    assert SECRET not in caplog.text
    assert info.value.__suppress_context__


def test_a_successful_call_logs_how_long_it_took(monkeypatch, caplog):
    fake_get(monkeypatch, [FakeResponse(200, {"ok": 1})])
    with caplog.at_level(logging.INFO):
        get_json(URL, params={"api_key": SECRET}, sleep=lambda s: None)
    assert "answered in" in caplog.text
    assert SECRET not in caplog.text
