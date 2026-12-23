import httpx
import pytest
from fastapi.testclient import TestClient

from riverscope import hosted

client = TestClient(hosted.app)


@pytest.mark.parametrize(
    "payload",
    [
        {"question": " "},
        {"question": "x" * 181},
        {"question": "streams", "provider": "twitch"},
        {"question": "streams", "mature": "yes"},
        {"question": "streams", "url": "http://localhost:8080/"},
    ],
)
def test_request_limits(payload):
    assert client.post("/v1/ask", json=payload).status_code == 422


def test_answers_only_include_selected_records(monkeypatch):
    monkeypatch.setattr(hosted.inference, "select_evidence", lambda *_: {1})
    response = client.post("/v1/ask", json={"question": "Mirage 1v3", "locale": "en"}).json()
    assert response["mode"] == "hosted model · extractive"
    [record] = response["sources"]
    assert response["answer"] == f"[1] {record['title']} — {record['text']}"
    assert record["route"].startswith("#cs2/")
    assert response["elapsed_ms"] >= 0


def test_missing_model_and_empty_result(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_URL", "")
    response = client.post("/v1/ask", json={"question": "wsop-85"}).json()
    assert response["mode"] == "retrieved record" and "Brian Rast" in response["answer"]
    missing = client.post("/v1/ask", json={"question": "wsop-99999"}).json()
    assert missing["mode"] == "no evidence" and missing["sources"] == [] and not missing["answer"]


def test_stream_scope_and_mature_gate(monkeypatch):
    calls = []
    monkeypatch.setattr(hosted, "update", lambda pair, age: calls.append(pair) or True)
    monkeypatch.setattr(hosted.inference, "select_evidence", lambda *_: {0})

    def search(*args, **kwargs):
        assert kwargs == {"provider": "kick", "topic": "casino", "mature": True}
        return [{"provider": "kick", "channel": "fixture", "text": "exact words"}]

    monkeypatch.setattr(hosted.streams, "search", search)
    body = {"question": "streams", "provider": "kick", "topic": "casino", "domain": "streams"}
    assert client.post("/v1/ask", json=body).json()["sources"] == []
    assert not calls
    response = client.post("/v1/ask", json={**body, "mature": True}).json()
    assert response["answer"] == "[1] fixture · exact words"
    assert response["mode"] == "hosted model · extractive" and calls == [("kick", "casino")]


def test_partial_refresh_reports_error_without_overwriting_last_good_time(monkeypatch):
    monkeypatch.setattr(hosted, "last_cycle", None)
    monkeypatch.setattr(hosted, "ready", lambda: True)
    monkeypatch.setattr(hosted, "update", lambda pair, age: True)
    good = client.post("/v1/refresh", json={}).json()
    assert good["last_cycle"] and good["ready"] and good["failed"] == []
    monkeypatch.setattr(hosted, "update", lambda pair, age: pair != ("kick", "cs2"))
    bad = client.post("/v1/refresh", json={}).json()
    assert bad["last_cycle"] == good["last_cycle"] and bad["failed"] == ["kick/cs2"]


def test_missing_provider_without_cached_data_returns_503(monkeypatch):
    def unavailable(*args):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(hosted.streams, "fetch", unavailable)
    monkeypatch.setattr(hosted.streams, "current", lambda *args: None)
    body = {"question": "streams", "domain": "streams", "provider": "kick", "topic": "cs2"}
    assert client.post("/v1/ask", json=body).status_code == 503
