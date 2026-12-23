from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from riverscope import api, streams

KICK = streams.Selection(provider="kick", topic="cs2")
YOUTUBE = streams.Selection(provider="youtube", topic="cs2")
NOW = datetime(2026, 2, 1, tzinfo=UTC).timestamp()
WATCH = "https://www.youtube.com/watch?v=abcdefghijk"


@pytest.fixture(autouse=True)
def clock(monkeypatch, tmp_path):
    clock = SimpleNamespace(now=NOW)
    monkeypatch.setattr(streams, "time", SimpleNamespace(time=lambda: clock.now))
    monkeypatch.setattr(api, "DATA", tmp_path)
    monkeypatch.delenv("LOCAL_LLM_URL", raising=False)
    streams.clear()
    yield clock
    streams.clear()


def channel(name, title="Final", **fields):
    return streams.Item(channel=name, title=title, url="https://kick.com/" + name, live=True, **fields)


def feed(*items, stamp=NOW, source="kick"):
    return streams.Feed(
        source=source,
        mode="streams" if source == "kick" else "atom",
        fetched_at=datetime.fromtimestamp(stamp, UTC).isoformat(),
        items=list(items),
    )


def test_filters_and_age_gate(tmp_path):
    streams.install(
        KICK, feed(channel("Alpha", language="ru-RU"), channel("Beta", language="en", mature=True))
    )
    streams.install(streams.Selection(provider="kick", topic="casino"), feed(channel("CasinoOnly")))
    video = streams.Item(channel="Upload", title="Final", url=WATCH, live=False)
    streams.install(YOUTUBE, feed(video, source="youtube"))

    def names(question, **filters):
        return [d["channel"] for d in streams.search(tmp_path, question, 5, **filters)]

    assert names("Кто стримит CS2?") == ["Alpha"]
    assert names("Кто ведёт эфир на русском на Кике?") == ["Alpha"]
    assert names("English streams") == []
    assert names("English streams", mature=True) == ["Beta"]
    assert names("Казино на Kick") == []
    assert names("Казино на Kick", mature=True) == ["CasinoOnly"]
    assert names("Какие видео на Ютубе по КС 2?") == ["Upload"]
    assert names("CS2", provider="youtube") == ["Upload"]
    assert names("Kick", provider="youtube") == []
    assert names("Покер", topic="cs2") == []
    for query in ("Что?", "   ", "Что сказал Alpha?", "Alpha unseen", '" OR *'):
        assert names(query) == []


def test_ranking_order_and_verbatim_excerpt(tmp_path):
    description = "Intro " * 80 + "Уникальная серия на Mirage." + " Outro" * 70
    video = streams.Item(
        channel="Studio",
        title="Match",
        url=WATCH,
        live=False,
        description=description,
        published_at="2026-01-01T12:30:00Z",
    )
    streams.install(YOUTUBE, feed(video, source="youtube"))
    [doc] = streams.search(tmp_path, "YouTube в описании Мираж", 3)
    assert doc["kind"] == "metadata" and doc["source"] == WATCH
    assert doc["published_at"] == video.published_at
    assert "Уникальная серия на Mirage." in doc["text"] and doc["text"] in description
    assert len(doc["text"]) <= 320

    streams.install(KICK, feed(channel("One", "Mirage"), channel("Mirage"), channel("Two", "Mirage")))
    hits = streams.search(tmp_path, "Kick Mirage", 2)
    assert [d["channel"] for d in hits] == ["Mirage", "One"]


def test_refresh_order_deduplication_and_expiry(clock, tmp_path):
    old = feed(channel("Alpha"), stamp=NOW - 300)
    streams.install(KICK, old)
    fresh = feed(channel("Beta"), channel("Beta"), channel("Delta"), stamp=NOW - 120)
    streams.install(KICK, fresh)
    assert streams.install(KICK, old) == fresh
    assert streams.status()[0]["items"] == 2
    assert [d["channel"] for d in streams.search(tmp_path, "Kick", 4)] == ["Beta", "Delta"]
    assert streams.search(tmp_path, "Alpha", 4) == []
    clock.now = NOW - 120 + streams.TTL - 1
    assert streams.current("kick", "cs2").feed == fresh
    clock.now += 1
    assert streams.search(tmp_path, "Kick", 4) == []
    assert streams.current("kick", "cs2") is None
    assert streams.status() == []
    with pytest.raises(ValueError):
        streams.install(KICK, fresh)


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "https://kick.com@evil.invalid/bad",
        WATCH,
        "https://kick.com/../x",
    ],
)
def test_invalid_refresh_keeps_last_valid_index(tmp_path, url):
    good = channel("Alpha", thumbnail="https://kick.com.evil.invalid/a.jpg")
    installed = streams.install(KICK, feed(good, stamp=NOW - 5))
    assert not installed.items[0].thumbnail
    bad = channel("Bad").model_copy(update={"url": url})
    with pytest.raises(ValueError):
        streams.install(KICK, feed(channel("New"), bad))
    assert [d["channel"] for d in streams.search(tmp_path, "Kick", 4)] == ["Alpha"]


def test_reject_mismatched_or_future_feed():
    for wrong in (
        feed(source="youtube"),
        feed().model_copy(update={"mode": "atom"}),
        feed(stamp=NOW + 3600),
        feed().model_copy(update={"fetched_at": "2026-02-01T00:00:00"}),
    ):
        with pytest.raises(ValueError):
            streams.install(KICK, wrong)
    assert streams.status() == []


def test_sync_and_ask_survive_one_source_failure(monkeypatch, clock):
    sample = feed(channel("Alpha", "Mirage final"), channel("Hidden", mature=True))
    calls = []

    def fetch(self, request):
        assert request.method == "GET"
        assert request.url.host == "127.0.0.1" and request.url.query == b"topic=cs2"
        calls.append(request.url.path)
        if len(calls) > 1:
            raise httpx.ConnectError("private upstream details")
        return httpx.Response(200, json=sample.model_dump())

    monkeypatch.setenv("RIVERSCOPE_COLLECTOR", "local")
    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fetch)
    client = TestClient(api.app)

    def sync(selection):
        return client.post("/api/streams/sync", json=selection.model_dump())

    result = sync(KICK)
    assert result.status_code == 200 and result.json()["offline"] is False
    assert result.json()["fetched_at"] == sample.fetched_at
    failed = sync(YOUTUBE)
    assert failed.status_code == 502 and "private" not in failed.text
    cached = sync(KICK)
    assert cached.json()["offline"] is True and cached.json()["fetched_at"] == sample.fetched_at
    question = {
        "domain": "streams",
        "provider": "kick",
        "topic": "cs2",
        "mature": False,
        "question": "Кто стримит CS2 на Kick?",
    }
    response = client.post("/api/ask", json=question)
    assert response.headers["cache-control"] == "no-store"
    answer = response.json()
    assert answer["mode"] == "retrieved record" and "Mirage final" in answer["answer"]
    assert [d["source"] for d in answer["sources"]] == [sample.items[0].url]
    assert "Hidden" not in str(answer)
    assert calls == ["/v1/live/kick", "/v1/live/youtube", "/v1/live/kick"]

    clock.now += streams.TTL
    assert sync(KICK).status_code == 502
    assert client.post("/api/ask", json=question).json()["sources"] == []


def test_model_selects_only_visible_citations(monkeypatch):
    sample = feed(channel("Alpha"), channel("Hidden", mature=True), channel("Beta", "Overtime"))
    streams.install(KICK, sample)
    monkeypatch.setenv("LOCAL_LLM_URL", "http://127.0.0.1:8081/v1")

    def select(self, request):
        assert str(request.url) == "http://127.0.0.1:8081/v1/chat/completions"
        assert b"Hidden" not in request.content and b"Overtime" in request.content
        return httpx.Response(200, json={"choices": [{"message": {"content": '{"evidence":[1]}'}}]})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", select)
    client = TestClient(api.app)
    data = client.post("/api/ask", json={"question": "Who is streaming CS2 on Kick?"}).json()
    assert data["mode"] == "local model · extractive"
    assert data["answer"] == "[1] Beta · Overtime"
    assert [d["source"] for d in data["sources"]] == [sample.items[-1].url]
    assert client.delete("/api/streams").json()["feeds"] == []
    assert client.get("/api/streams").json()["feeds"] == []


def test_sync_rejects_arbitrary_network_targets(monkeypatch):
    monkeypatch.setattr(streams, "fetch", lambda selection: pytest.fail("unexpected network access"))
    client = TestClient(api.app)
    for extra in ({"provider": "twitch"}, {"topic": "../live"}, {"url": "http://example.invalid/"}):
        assert client.post("/api/streams/sync", json=KICK.model_dump() | extra).status_code == 422


def test_imported_captions_reach_offline_ask_without_a_live_feed(tmp_path, monkeypatch):
    from riverscope import captions

    path = tmp_path / "local.vtt"
    path.write_text("WEBVTT\n\n00:01:12.000 --> 00:01:15.500\nКоманда заняла центр на Mirage.\n")
    recording = SimpleNamespace(
        path=path,
        source=WATCH,
        title="Synthetic replay",
        channel="Studio",
        topic="cs2",
        provider="youtube",
        mature=False,
        rights_confirmed=True,
        delete=False,
    )
    assert captions.replace(tmp_path, recording) == 1
    monkeypatch.setattr(streams, "fetch", lambda selection: pytest.fail("unexpected fetch"))
    client = TestClient(api.app)
    answer = client.post("/api/ask", json={"question": "Субтитры YouTube Mirage"}).json()
    assert answer["mode"] == "retrieved record"
    assert "Команда заняла центр" in answer["answer"]
    [source] = answer["sources"]
    assert source["kind"] == "caption" and source["source"] == WATCH + "&t=72s"
    assert source["end_seconds"] == 75.5
    assert client.post("/api/ask", json={"question": "Субтитры Kick Mirage"}).json()["sources"] == []


def test_configured_vs_unconfigured(monkeypatch):
    def unavailable(self, request):
        return httpx.Response(503, json={"error": "not_configured"})

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", unavailable)
    response = TestClient(api.app).post("/api/streams/sync", json=KICK.model_dump())
    assert response.status_code == 503 and response.json() == {"error": "not_configured"}


def test_timestamped_chapters_preserve_source_and_filter_live(tmp_path):
    chapter = streams.Item(
        channel="Inside",
        title="Update",
        url=WATCH,
        live=False,
        description="Intro\r\n01:06:50 Complete iGaming coverage\r\n02:75 Invalid timestamp",
    )
    broadcast = streams.Item(channel="Streaming", title="Show", url=WATCH[:-1] + "z", live=True)
    selection = streams.Selection(provider="youtube", topic="casino")
    streams.install(
        selection, feed(broadcast, chapter, source="youtube").model_copy(update={"mode": "search"})
    )

    def ask(q):
        return streams.search(tmp_path, q, 3, provider="youtube", topic="casino", mature=True)

    [doc] = ask("Что про iGaming?")
    assert doc["kind"] == "chapter" and doc["start_seconds"] == 4010
    assert doc["text"] == "01:06:50 Complete iGaming coverage"
    assert doc["source"] == WATCH + "&t=4010s"
    assert ask("Invalid")[0]["kind"] == "metadata"
    assert [r["channel"] for r in ask("Какие каналы в эфире?")] == ["Streaming"]
    assert [r["channel"] for r in ask("Покажи последние видео")] == ["Inside"]
    assert not streams.search(tmp_path, "iGaming", 3)
    assert streams.status()[0]["live"] == 1


def test_youtube_chapter_survives_competing_live_titles(tmp_path):
    videos = [
        streams.Item(channel=f"Live {i}", title="iGaming", live=True, url=WATCH[:-1] + str(i))
        for i in range(5)
    ]
    video = streams.Item(
        channel="Publisher", title="Review", live=False, url=WATCH, description="06:50 iGaming coverage"
    )
    snap = feed(*videos, video, source="youtube").model_copy(update={"mode": "search"})
    casino = streams.Selection(provider="youtube", topic="casino")
    streams.install(casino, snap)

    def find(q):
        return streams.search(tmp_path, q, 3, provider="youtube", topic="casino", mature=True)

    assert find("Что про iGaming?")[0]["source"] == WATCH + "&t=410s"
    matches = find("Кто сейчас в эфире?")
    assert len(matches) == 3 and all(d["live"] for d in matches)
    assert not streams.search(tmp_path, "Кто сейчас в эфире?", 3, provider="youtube", topic="casino")
