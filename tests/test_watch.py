import io
import json
import threading
import time
from contextlib import contextmanager
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from riverscope import hosted, publisher, radio, streams, watch

client = TestClient(hosted.app)
HOST = "media.example.com"
TAG = "[RiverScope:media.example.com]"
YT = "example1234"
KICK = "aaaaaaaa-3333-4444-8888-bbbbbbbbbbbb"


def broadcast(provider):
    youtube = provider == "youtube"
    return {
        "title": "Poker " + TAG,
        "url": "https://www.youtube.com/watch?v=" + YT if youtube else "https://kick.com/example",
        "channel": "Sample channel",
        "channel_id": "UC" + "a" * 22 if youtube else "3478378",
        "broadcast_id": YT if youtube else KICK,
        "live": True,
        "started_at": radio.iso(time.time() - 300),
        "license": watch.CC if youtube else "",
    }


def permission(provider, row):
    return {
        "provider": provider,
        "channel_id": row["channel_id"],
        "broadcast_id": row["broadcast_id"],
        "rights_holder": True,
        "simulcast": True,
        "transcribe": True,
        "public_quotes": True,
        "language": "en",
        "expires_at": radio.iso(time.time() + 600),
        "audio_path": "/poker.mp3",
    }


@pytest.fixture
def monitor(monkeypatch):
    worker = watch.Monitor()
    monkeypatch.setattr(hosted, "watcher", worker)
    sources = {}
    for provider, topic in watch.PAIRS:
        for mode in [watch.CC, "search"] if provider == "youtube" else ["streams"]:
            sources[topic, mode] = {
                "source": provider,
                "mode": mode,
                "items": [],
                "fetched_at": radio.iso(time.time()),
            }

    def read(origin, path, topic, *, background):
        assert origin == "loopback" and background
        mode = {
            "/v1/live/kick": "streams",
            "/v1/live/youtube": "search",
            "/v1/radio/candidates": watch.CC,
        }[path]
        response = sources[topic, mode]
        if response is None:
            raise OSError("down")
        return json.dumps(response)

    monkeypatch.setattr(streams, "read_feed", read)
    monkeypatch.setattr(publisher, "manifest", Mock(side_effect=AssertionError))
    yield worker, sources
    worker.window.db.close()


def test_discovery_is_not_consent(monitor):
    worker, sources = monitor
    row = broadcast("youtube")
    row["title"] = "Creative Commons • free audio • https://other.example.com/music"
    sources["poker", "search"]["items"] = [row]
    sources["poker", watch.CC]["items"] = [row]
    sources["casino", "streams"]["items"] = [
        broadcast("kick") | {"title": "Public podcast", "description": TAG}
    ]
    sources["casino", watch.CC]["discovery_pending"] = True
    assert worker.snapshot()["status"] == "starting"
    worker.scan("loopback")
    result = client.get("/v1/watch").json()
    youtube, pending, _, kick = result["feeds"]
    assert youtube["live"] == youtube["cc"] == 1 and kick["cc"] == 0 and kick["live"] == 1
    assert pending["discovery_pending"] and pending["ok"]
    assert not result["active"] and result["status"] == "searching"
    publisher.manifest.assert_not_called()


@pytest.mark.parametrize(
    "change",
    [
        {"provider": "kick"},
        {"channel_id": "another"},
        {"broadcast_id": "other"},
        {"language": "ru"},
        {"rights_holder": False},
        {"simulcast": False},
        {"transcribe": 1},
        {"public_quotes": "true"},
        {"audio_path": "https://elsewhere.com"},
        {"audio_path": "/../hidden"},
        {"expires_at": "2010-01-01T00:00Z"},
        {"expires_at": "2099-01-01T00:00Z"},
        {"expires_at": "2032-02-28"},
        {"unknown": True},
    ],
)
def test_consent_must_be_current_explicit_and_specific(change):
    row = broadcast("youtube")
    with pytest.raises(ValueError):
        watch.approve(
            ("youtube", "poker"),
            watch.Broadcast(**row),
            time.time(),
            HOST,
            permission("youtube", row) | change,
        )


@pytest.mark.parametrize(
    "change",
    [
        {"live": False},
        {"started_at": "invalid"},
        {"started_at": "2099-01-01T12:00Z"},
        {"url": "https://other.example.com/"},
        {"channel_id": ""},
        {"broadcast_id": "mismatch123"},
        {"title": TAG + " [RiverScope:other.example.com]"},
        {"title": "[RiverScope:127.0.0.1]"},
    ],
)
def test_no_arbitrary_publisher_requests(monitor, change):
    worker, sources = monitor
    sources["poker", "search"]["items"] = [broadcast("youtube") | change]
    worker.scan("loopback")
    assert not worker.current()
    publisher.manifest.assert_not_called()


@pytest.mark.parametrize("provider", ["kick", "youtube"])
def test_automatic_speech_and_revocation(monitor, monkeypatch, provider):
    worker, sources = monitor
    row = broadcast(provider)
    if provider == "youtube":
        row.update(title="Poker", description="https://media.example.com/.well-known/riverscope.json")
        sources["poker", watch.CC]["items"] = [row]
    else:
        sources["poker", "streams"]["items"] = [row]
    data = permission(provider, row)
    manifest = Mock(return_value=data)
    monkeypatch.setattr(publisher, "manifest", manifest)
    worker.scan("loopback")
    manifest.assert_called_once_with(HOST)
    sid = worker.current()
    assert sid and worker.snapshot()["status"] == "connecting"
    assert sum(row["approved"] for row in worker.feeds) == 1
    assert HOST not in json.dumps(client.get("/v1/watch").json())
    stop = threading.Event()
    attempts = []

    @contextmanager
    def audio(h, p):
        attempts.append((h, p))
        if len(attempts) == 1:
            raise OSError("temporary failure")
        yield io.BytesIO(b"source")

    def decode(reader):
        assert reader.read(10) == b"source"
        yield ("Call on the river", time.time() - 26, time.time() - 14)
        yield ("More chips", time.time() - 14, time.time() - 2)
        stop.set()

    monkeypatch.setattr(publisher, "audio", audio)
    monkeypatch.setattr(radio, "recognizer", lambda *_: object())
    monkeypatch.setattr(radio, "decode_mp3", decode)
    monkeypatch.setattr(radio, "transcribe", lambda rec, frames, stop: frames)
    monkeypatch.setattr(worker.changed, "wait", lambda delay: None)
    monkeypatch.setattr(hosted.inference, "select_evidence", lambda *args: {0})
    worker.listen(stop, "model")
    assert attempts == [(HOST, "/poker.mp3")] * 2
    path = "/v1/watch/speech"
    assert client.post(path, json={"mature": False}).json() == {"stream": None, "segments": []}
    assert client.post(path, json={"mature": "true"}).status_code == 422
    assert client.post(path, json={"mature": True, "host": HOST}).status_code == 422
    feed = client.post(path, json={"mature": True}).json()
    assert feed["stream"]["proof"] == "https://" + HOST + watch.PROOF
    assert feed["stream"]["id"] == sid
    first, last = feed["segments"]
    question = {
        "domain": "watch",
        "stream_id": sid,
        "question": "Что говорили про ривер?",
        "mature": True,
    }
    for extra in (
        {"domain": "archive"},
        {"station": "WWG98"},
        {"provider": provider},
        {"stream_id": None},
        {"stream_id": "*"},
    ):
        assert client.post("/v1/ask", json=question | extra).status_code == 422
    for extra in ({"mature": False}, {"stream_id": "f" * 24}, {"question": "roulette"}):
        assert not client.post("/v1/ask", json=question | extra).json()["sources"]
    for query, expected in [
        (question["question"], first),
        ("Что прозвучало последним?", last),
        ("What was said most recently?", last),
    ]:
        result = client.post("/v1/ask", json=question | {"question": query}).json()
        assert result["mode"] == "hosted model · extractive"
        [doc] = result["sources"]
        assert doc.items() >= expected.items() and doc["source"] == row["url"]
        assert doc["stream_id"] == sid and doc["kind"] == "watch" and " UTC" in doc["author"]

    def revoke(*args):
        data["public_quotes"] = False
        worker.scan("loopback")
        return {0}

    monkeypatch.setattr(hosted.inference, "select_evidence", revoke)
    result = client.post("/v1/ask", json=question).json()
    assert result["sources"] == [] and result["answer"] == ""
    assert not worker.current() and worker.window.rows() == []


def test_isolation_and_stale_sources(monitor, monkeypatch):
    worker, sources = monitor
    sources["poker", "search"] = None
    sources["poker", watch.CC] = None
    row = broadcast("kick")
    feed = sources["casino", "streams"]
    feed["items"] = [row]
    data = permission("kick", row)
    monkeypatch.setattr(publisher, "manifest", lambda _: data)
    worker.scan("loopback")
    sid = worker.current()
    assert sid and not worker.feeds[0]["ok"]
    worker.window.publish("jackpot", time.time() - 20, time.time() - 8)
    worker.scan("loopback")
    assert worker.search(sid, "Джекпот")
    row["broadcast_id"] = data["broadcast_id"] = "b" + KICK[1:]
    worker.scan("loopback")
    assert worker.current() != sid and worker.window.rows() == []
    worker.window.publish("second", time.time() - 12, time.time())
    feed["fetched_at"] = radio.iso(time.time() - watch.TTL - 1)
    worker.scan("loopback")
    assert (
        not worker.current() and not worker.window.rows() and worker.snapshot()["status"] == "degraded"
    )


def test_authorization_expires_between_scans(monitor, monkeypatch):
    worker, sources = monitor
    row = broadcast("kick")
    sources["casino", "streams"]["items"] = [row]
    now = time.time()
    monkeypatch.setattr(
        publisher, "manifest", lambda _: permission("kick", row) | {"expires_at": radio.iso(now + 5)}
    )
    worker.scan("loopback")
    sid = worker.current()
    worker.window.publish("a bet", now - 12, now)
    reader = watch.LiveReader(io.BytesIO(b"abc"), lambda: worker.current() == sid)
    assert reader.read(1) == b"a"
    monkeypatch.setattr(time, "time", lambda: now + 6)
    assert reader.read(1) == b"" and worker.speech(True)["stream"] is None and not worker.window.rows()


def rss(row):
    return f"""<rss version="2.0" xmlns:podcast="https://podcastindex.org/namespace/1.0">
    <channel><title>Example</title><language>en-US</language>
    <podcast:license>CC-BY-4.0</podcast:license>
    <podcast:liveItem start="{row["started_at"]}" status="live">
    <guid>test-1</guid><title>Final table</title>
    <enclosure url="https://media.example.com/live.mp3" type="audio/mpeg" />
    <podcast:contentLink href="{row["url"]}">Live</podcast:contentLink>
    </podcast:liveItem></channel></rss>"""


@pytest.mark.parametrize("provider", ["youtube", "kick"])
def test_public_podcast_license_and_link_back_without_custom_marker(monitor, monkeypatch, provider):
    worker, sources = monitor
    row = broadcast(provider)
    row["title"] = "Poker https://media.example.com/episodes/feed.xml"
    if provider == "youtube":
        sources["poker", "search"] = None
        sources["poker", watch.CC]["items"] = [row]
    else:
        sources["casino", "streams"]["items"] = [row]
    reader = Mock(return_value=rss(row).encode())
    monkeypatch.setattr(publisher, "rss", reader)
    worker.scan("loopback")
    reader.assert_called_once_with(HOST, "/episodes/feed.xml")
    stream = worker.speech(True)["stream"]
    assert stream["license"] == "CC-BY-4.0" and stream["credit"] == "Example · Final table"
    assert stream["proof"] == "https://media.example.com/episodes/feed.xml"
    assert stream["audio_source"] == "https://media.example.com/live.mp3"
    assert stream["license_url"] == "https://creativecommons.org/licenses/by/4.0/"
    if provider == "youtube":
        assert worker.feeds[0]["ok"] and worker.feeds[0]["partial"]
    worker.window.publish("Call", time.time() - 2, time.time())
    [doc] = worker.search(stream["id"], "call")
    assert doc["credit"] == stream["credit"] and doc["license"] == stream["license"]
    reader.return_value = reader.return_value.replace(b"test-1", b"test-2")
    worker.scan("loopback")
    assert worker.current() != stream["id"] and worker.window.rows() == []
    reader.return_value = reader.return_value.replace(b"CC-BY-4.0", b"CC-BY-ND-4.0")
    worker.scan("loopback")
    assert worker.current() is None


@pytest.mark.parametrize(
    "old,new",
    [
        ('status="live"', 'status="pending"'),
        ('status="live"', 'status="live" end="2020-01-01T00:00Z"'),
        ("CC-BY-4.0", "all-rights-reserved"),
        ("<podcast:license>", '<podcast:license url="https://example.com/license">'),
        ("CC-BY-4.0", "CC-BY-NC-4.0"),
        ("<guid>", "<podcast:license>CC0-1.0</podcast:license><guid>"),
        ("en-US", "de"),
        ("https://media.example.com/", "https://other.example.com/"),
        ("live.mp3", "../bad"),
        ("audio/mpeg", "text/html"),
        ("example1234", "other000000"),
        ("<rss ", '<!DOCTYPE rss [<!ENTITY test "invalid">]><rss '),
        ("</channel>", ""),
    ],
)
def test_reject_mismatched_or_unsafe_rss(old, new):
    row = broadcast("youtube")
    document = rss(row).replace(old, new).encode()
    with pytest.raises(ValueError):
        watch.podcast.grant(document, HOST, watch.Broadcast(**row), time.time())


def test_missing_link_or_different_start_time_rejects_a_reused_kick_channel():
    row = broadcast("kick")
    data = rss(row).encode()
    row["started_at"] = radio.iso(time.time() - 700)
    with pytest.raises(ValueError):
        watch.podcast.grant(data, HOST, watch.Broadcast(**row), time.time())
