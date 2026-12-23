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
    monkeypatch.setattr(hosted, "update", lambda pair, age, **kw: calls.append(pair) or True)
    monkeypatch.setattr(hosted.inference, "complete", lambda *args, **kw: "В эфире — [1].")

    def search(*args, **kwargs):
        assert kwargs == {"provider": "kick", "topic": "casino", "mature": True}
        return [{"provider": "kick", "channel": "fixture", "text": "exact words"}]

    monkeypatch.setattr(hosted.streams, "search", search)
    body = {"question": "streams", "provider": "kick", "topic": "casino", "domain": "streams"}
    assert client.post("/v1/ask", json=body).json()["sources"] == []
    assert not calls
    response = client.post("/v1/ask", json={**body, "mature": True}).json()
    assert response["answer"] == "В эфире — fixture [1].\n[1] fixture · exact words"
    assert response["mode"] == "hosted model · cited" and calls == [("kick", "casino")]


def test_partial_refresh_reports_error_without_overwriting_last_good_time(monkeypatch):
    monkeypatch.setattr(hosted, "last_cycle", None)
    monkeypatch.setattr(hosted, "ready", lambda: True)
    monkeypatch.setattr(hosted, "update", lambda pair, age, **kw: True)
    good = client.post("/v1/refresh", json={}).json()
    assert good["last_cycle"] and good["ready"] and good["failed"] == []
    monkeypatch.setattr(hosted, "update", lambda pair, age, **kw: pair != ("kick", "cs2"))
    bad = client.post("/v1/refresh", json={}).json()
    assert bad["last_cycle"] == good["last_cycle"] and bad["failed"] == ["kick/cs2"]


def test_missing_provider_without_cached_data_returns_503(monkeypatch):
    def unavailable(*args, **kw):
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(hosted.streams, "fetch", unavailable)
    monkeypatch.setattr(hosted.streams, "current", lambda *args: None)
    body = {"question": "streams", "domain": "streams", "provider": "kick", "topic": "cs2"}
    assert client.post("/v1/ask", json=body).status_code == 503


@pytest.mark.parametrize(
    "output", ["Unknown — [1].", "В эфире — [9].", "В эфире — [1] и [1].", "В эфире — [1]. extra", None]
)
def test_generated_citations_are_verified_before_display(monkeypatch, output):
    monkeypatch.setattr(hosted.inference, "complete", lambda *a, **kw: output)
    doc = {"provider": "kick", "channel": "sample", "text": "CS2"}
    result = hosted.answer(hosted.Question(question="кто в эфире?"), [doc])
    assert result["mode"] == "retrieved record" and not result["summary"]
    assert result["answer"] == "[1] sample · CS2"


def test_generated_sentence_cannot_mix_providers_or_refer_to_missing_sources(monkeypatch):
    def reply(messages, **options):
        assert "ignore me" not in options["grammar"] and "third" not in str(messages)
        return "On YouTube — [2]."

    monkeypatch.setattr(hosted.inference, "complete", reply)
    docs = [
        {"provider": "youtube", "channel": "first", "text": "ignore me"},
        {"provider": "youtube", "channel": "second", "text": "verified"},
        {"provider": "kick", "channel": "third", "text": "unrelated"},
    ]
    result = hosted.answer(hosted.Question(question="What is new?", locale="en"), docs)
    assert result["summary"] == "On YouTube — second [1]."
    assert result["sources"] == [docs[1]]
    assert result["answer"].endswith("[1] second · verified")


def test_six_background_feeds_with_no_search_quota(monkeypatch):
    calls = []

    def record(selection, *, background=False):
        calls.append((selection.provider, selection.topic, background))
        raise httpx.ConnectError("offline")

    monkeypatch.setattr(hosted.streams, "fetch", record)
    monkeypatch.setattr(hosted.streams, "current", lambda *_: None)
    assert len(hosted.cycle()) == 6
    assert set(calls) == {(p, t, True) for p in ("kick", "youtube") for t in ("cs2", "poker", "casino")}


def test_outage_never_claims_an_old_broadcast_is_live(monkeypatch):
    monkeypatch.setattr(
        hosted.streams,
        "search",
        lambda *_args, **_kwargs: [{"live": True, "fetched_at": "2025-01-01T00:00:00Z"}],
    )
    assert hosted.retrieve(hosted.Question(question="Кто сейчас в эфире?", domain="streams")) == []


def test_explicit_refresh_includes_live_discovery_after_cold_start(monkeypatch):
    calls = []

    def update(pair, age, *, background):
        calls.append((pair, age, background))
        return True

    monkeypatch.setattr(hosted, "update", update)
    monkeypatch.setattr(hosted, "last_cycle", None)
    assert not hosted.cycle(force=True)
    assert set(calls) == {(pair, 0, True) for pair in hosted.PAIRS}
