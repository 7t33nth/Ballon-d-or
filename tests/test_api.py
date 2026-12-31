import gzip
import json

import pytest
import requests

from ballon import api
from ballon.api import ApiError, PitchAPI, QuotaExceeded


class FakeResponse:
    """Фейковый ответ API."""

    def __init__(self, data=None, status_code=200, headers=None):
        self.status_code = status_code
        self.headers = dict(headers or {})
        self._data = {} if data is None else data

    def json(self):
        return {"data": self._data}


class FakeSession:
    """Фейковая сессия: отдаёт ответы по очереди."""

    def __init__(self, responses):
        self.headers = {}
        self.responses = list(responses)
        self.calls = []

    def get(self, url, timeout=None):
        self.calls.append((url, timeout))
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def make_api(tmp_path, responses, **kwargs):
    """Собирает PitchAPI с фейковой сессией и записью sleep."""
    session = FakeSession(responses)
    sleeps = []
    api = PitchAPI(
        cache_dir=tmp_path,
        session_factory=lambda: session,
        sleep=sleeps.append,
        min_interval=0,
        **kwargs,
    )
    return api, session, sleeps


def test_get_returns_data_field(tmp_path):
    api, session, _ = make_api(tmp_path, [FakeResponse({"items": [1, 2]})])

    assert api.get("films/1") == {"items": [1, 2]}
    assert len(session.calls) == 1
    assert session.calls[0][0] == "https://api.pitchapi.dev/v1/films/1"
    assert session.calls[0][1] == 30
    assert api.requests_made == 1


def test_second_get_uses_gzip_cache(tmp_path):
    api, session, _ = make_api(tmp_path, [FakeResponse({"n": 1})])

    assert api.get("films/1") == {"n": 1}
    assert api.get("films/1") == {"n": 1}

    assert len(session.calls) == 1
    cached = api.cache_path("films/1")
    assert cached.exists()
    with gzip.open(cached, "rt", encoding="utf-8") as fh:
        assert json.load(fh) == {"n": 1}


def test_use_cache_false_requests_again(tmp_path):
    api, session, _ = make_api(
        tmp_path, [FakeResponse({"n": 1}), FakeResponse({"n": 2})]
    )

    assert api.get("films/1") == {"n": 1}
    assert api.get("films/1", use_cache=False) == {"n": 2}
    assert len(session.calls) == 2


def test_429_retry_after_waits_and_retries(tmp_path):
    api, session, sleeps = make_api(
        tmp_path,
        [
            FakeResponse(status_code=429, headers={"Retry-After": "7"}),
            FakeResponse({"ok": True}),
        ],
    )

    assert api.get("films/1") == {"ok": True}
    assert len(session.calls) == 2
    assert sleeps == [7.0]


def test_500_then_200(tmp_path):
    api, session, sleeps = make_api(
        tmp_path, [FakeResponse(status_code=500), FakeResponse({"ok": True})]
    )

    assert api.get("films/1") == {"ok": True}
    assert len(session.calls) == 2
    assert sleeps == [1.0]


def test_connection_error_then_200(tmp_path):
    api, session, sleeps = make_api(
        tmp_path, [requests.ConnectionError("boom"), FakeResponse({"ok": True})]
    )

    assert api.get("films/1") == {"ok": True}
    assert len(session.calls) == 2
    assert sleeps == [1.0]


def test_only_errors_raise_after_retries(tmp_path):
    api, session, sleeps = make_api(
        tmp_path,
        [
            requests.ConnectionError("boom"),
            requests.ConnectionError("boom"),
            requests.ConnectionError("boom"),
        ],
        retries=3,
    )

    with pytest.raises(ApiError):
        api.get("films/1")
    assert len(session.calls) == 3
    assert len(sleeps) == 2


def test_403_raises_after_one_request(tmp_path):
    api, session, sleeps = make_api(
        tmp_path, [FakeResponse(status_code=403), FakeResponse({"ok": True})]
    )

    with pytest.raises(ApiError):
        api.get("films/1")
    assert len(session.calls) == 1
    assert sleeps == []


def test_low_quota_blocks_next_request(tmp_path):
    api, session, _ = make_api(
        tmp_path, [FakeResponse({"n": 1}, headers={"X-Quota-Remaining": "10"})]
    )

    assert api.get("films/1") == {"n": 1}
    assert api.quota_remaining == 10

    # Кэш не обновляется: следующий запрос упирается в резерв
    with pytest.raises(QuotaExceeded):
        api.get("films/1", use_cache=False)
    assert len(session.calls) == 1


def test_long_retry_after_raises_quota_exceeded(tmp_path):
    api, session, sleeps = make_api(
        tmp_path, [FakeResponse(status_code=429, headers={"Retry-After": "4000"})]
    )

    with pytest.raises(QuotaExceeded):
        api.get("films/1")
    assert len(session.calls) == 1
    assert sleeps == []


def test_api_key_header_set(tmp_path):
    api, session, _ = make_api(tmp_path, [FakeResponse({"n": 1})], api_key="secret")

    api.get("films/1")
    assert session.headers["X-API-KEY"] == "secret"


def test_empty_api_key_adds_no_header(tmp_path):
    api, session, _ = make_api(tmp_path, [FakeResponse({"n": 1})], api_key="")

    api.get("films/1")
    assert "X-API-KEY" not in session.headers


def test_missing_resource_is_not_requested_forever(tmp_path, monkeypatch):
    calls = []

    class Gone:
        headers: dict = {}

        def get(self, url, timeout):
            calls.append(url)
            return type("Response", (), {"status_code": 404, "headers": {}})()

    client = api.PitchAPI(tmp_path, api_key="x", session_factory=Gone, sleep=lambda _: None)
    for _ in range(2):  # свежая отсутствующая запись перепроверяется
        with pytest.raises(api.NotFound):
            client.get("matches/m/advanced")
    later = api.time.time() + 30 * 86400
    monkeypatch.setattr(api.time, "time", lambda: later)
    with pytest.raises(api.NotFound):
        client.get("matches/m/advanced")

    assert len(calls) == 2
