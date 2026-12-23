import threading
import time

import httpx
import pytest
from fastapi.testclient import TestClient

from riverscope import hosted, radio

client = TestClient(hosted.app)
station = "WWG98"
video = "https://www.youtube.com/watch?v=nHUvw9ZzZx0"
body = {"domain": "radio", "station": station, "question": "Что прозвучало последним?"}


@pytest.fixture
def index(monkeypatch):
    transcript = radio.Transcript()
    monkeypatch.setattr(hosted, "transcript", transcript)
    now = time.time()
    transcript.tune(
        station, {"url": video, "checked_at": radio.iso(now), "started_at": radio.iso(now - 60)}
    )
    transcript.publish("The winds are from the west", now - 25, now - 13)
    transcript.publish("The pressure is falling", now - 13, now - 1)
    yield transcript
    transcript.db.close()


def test_live_transcript_is_shared_by_feed_and_ask(index, monkeypatch):
    monkeypatch.setattr(hosted.inference, "select_evidence", lambda *args: {0})
    snapshot = client.get("/v1/radio").json()
    assert snapshot["status"] == "listening" and snapshot["youtube"]["url"] == video
    first, last = snapshot["segments"]
    for question, expected in [
        (body["question"], last),
        ("What was said most recently?", last),
        ("Что говорили про ветер?", first),
        ("What did they say about wind?", first),
        ("Что передали о давлении?", last),
    ]:
        result = client.post("/v1/ask", json={**body, "question": question}).json()
        assert result["mode"] == "hosted model · extractive"
        [doc] = result["sources"]
        assert doc.items() >= expected.items()
        assert doc["kind"] == "radio" and doc["source"] == video and doc["station"] == station
        assert expected["start_at"][11:19] + " UTC" in result["answer"]


def test_scope_and_evidence(index, monkeypatch):
    monkeypatch.setattr(hosted.inference, "select_evidence", lambda *args: None)
    assert client.post("/v1/ask", json=body).json()["mode"] == "retrieved record"
    for extra in [{"question": "casino"}, {"question": "wind * OR blackjack"}, {"station": "WWF83"}]:
        assert client.post("/v1/ask", json={**body, **extra}).json()["mode"] == "no evidence"
    for extra in [
        {"station": None},
        {"station": "../bad"},
        {"url": video},
        {"domain": "archive"},
        {"recording": "godot"},
        {"provider": "youtube"},
        {"topic": "poker"},
    ]:
        assert client.post("/v1/ask", json={**body, **extra}).status_code == 422


def test_expiry_and_station_switch(index, monkeypatch):
    now = time.time()
    monkeypatch.setattr(radio.time, "time", lambda: now + 301)
    assert index.snapshot()["youtube"] is None
    assert index.search(station, "winds")[0]["source"].endswith("#wwg98")
    monkeypatch.setattr(radio.time, "time", lambda: now + 901)
    assert not index.search(station, "latest") and not index.snapshot()["segments"]
    index.publish("Snow", now + 880, now + 892)
    index.tune("WWF83", None)
    assert not index.snapshot()["segments"]
    assert not index.search("WWF83", "snow")
    with pytest.raises(ValueError):
        index.tune("https://invalid.test", None)


def test_verification_uses_collector_and_drops_stale_or_invalid_results(monkeypatch):
    now = time.time()
    item = {"url": video, "station": station, "started_at": radio.iso(now - 900)}
    data = {"checked_at": radio.iso(now - 1), "items": [item, {**item, "station": "invalid"}]}

    def get(self, url):
        assert url == "http://127.0.0.1:8080/v1/radio/youtube"
        return httpx.Response(200, json=data, request=httpx.Request("GET", url))

    monkeypatch.setattr(httpx.Client, "get", get)
    assert list(radio.verified("http://127.0.0.1:8080")) == [station]
    data["checked_at"] = radio.iso(now - 301)
    assert not radio.verified("http://127.0.0.1:8080")
    data["checked_at"] = radio.iso(now)
    item["url"] = "https://other.invalid"
    assert not radio.verified("http://127.0.0.1:8080")


def test_join_split_words_and_flush_the_tail_on_silence():
    text, pending, boundary = radio.complete_words(
        ["NY", " WIND", " TH", "IR"], [0.1, 1, 11.3, 11.6], "", 12
    )
    assert (text, pending, boundary) == ("WIND", "THIR", 11.3)
    text, pending, boundary = radio.complete_words(["TY", " MI", "LES"], [0, 1.2, 1.6], pending, 12)
    assert (text, pending, boundary) == ("THIRTY", "MILES", 1.2)
    assert radio.complete_words([], [], pending, 12) == ("MILES", "", 12)


def test_clock_tracks_audio_not_arrival_bursts(monkeypatch):
    class Decoder:
        def create_stream(self):
            return self

        def accept_waveform(self, rate, samples):
            assert rate == 16000

        def reset(self, stream):
            pass

        def is_ready(self, stream):
            return False

        def tokens(self, stream):
            return [" HELLO", " WORLD"]

        def timestamps(self, stream):
            return [0.1, 11.25]

    # Six seconds of initial buffering, followed by irregular delivery.
    clock = iter([100, 100, 100, 106, 106, 106, 116, 124])
    monkeypatch.setattr(radio.time, "time", lambda: next(clock))
    frames = [range(radio.RATE * 2)] * 12
    words = list(radio.transcribe(Decoder(), frames, threading.Event()))
    assert words == [("Hello", 94, 105.25), ("World hello", 105.25, 117.25)]


def test_worker_recovers_from_failed_receiver(index, monkeypatch):
    stop = threading.Event()
    tried = []

    def source(name):
        tried.append(name)
        if name == station:
            raise OSError("failed")
        yield "recovered", time.time() - 12, time.time()
        stop.set()

    monkeypatch.setattr(stop, "wait", lambda seconds: None)
    monkeypatch.setattr(radio, "recognizer", lambda *_: object())
    monkeypatch.setattr(radio, "verified", lambda *_: {station: None, "WWF83": None})
    monkeypatch.setattr(radio, "audio", source)
    monkeypatch.setattr(radio, "transcribe", lambda rec, frames, stop: frames)
    radio.listen(stop, "model", "collector", index)
    assert tried == [station, "WWF83"] and index.station == "WWF83"
    assert not index.search(station, "wind")
    assert index.search("WWF83", "latest")[0]["text"] == "recovered"
