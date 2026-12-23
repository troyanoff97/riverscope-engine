import json

import pytest
from fastapi.testclient import TestClient

from riverscope import hosted, speech, transcribe

client = TestClient(hosted.app)
request = {
    "domain": "speech",
    "question": "Сколько экранов у игрового автомата?",
    "recording": "casino",
}


def test_isolation_and_age_gate(monkeypatch):
    monkeypatch.setattr(hosted, "update", lambda *_: pytest.fail("live source requested"))
    monkeypatch.setattr(hosted.inference, "complete", lambda *_: pytest.fail("unnecessary inference"))
    assert client.post("/v1/ask", json=request).json()["sources"] == []
    for change in [
        {"recording": None},
        {"domain": "streams"},
        {"provider": "kick"},
        {"topic": "poker"},
        {"recording": "../../data"},
        {"mature": "yes"},
    ]:
        assert client.post("/v1/ask", json=request | change).status_code == 422
    for missing in ("ксилофон", "**", "NEAR (!!!)"):
        response = client.post("/v1/ask", json=request | {"question": missing, "mature": True})
        assert response.json()["mode"] == "no evidence"


def test_recorded_speech_and_verified_time(monkeypatch):
    monkeypatch.setattr(hosted.inference, "complete", lambda *_a, **_kw: '{"evidence":[0]}')
    result = client.post("/v1/ask", json=request | {"mature": True}).json()
    [doc] = result["sources"]
    assert result["mode"] == "hosted model · extractive"
    assert doc["kind"] == "caption" and "два экрана" in result["answer"]
    assert "two screens" in doc["text"]
    assert doc["source"] == "https://www.youtube.com/watch?v=k1LUixPsHJM&t=290s"
    assert 290 <= doc["start_seconds"] < 291 < doc["end_seconds"]
    monkeypatch.setattr(hosted.inference, "complete", lambda *_a, **_kw: '{"evidence":[9999]}')
    english = request | {"locale": "en", "question": "How many screens?", "mature": True}
    fallback = client.post("/v1/ask", json=english).json()
    assert fallback["mode"] == "retrieved record" and "two screens" in fallback["answer"]
    assert fallback["sources"] == [doc]


@pytest.mark.parametrize("name", ["godot", "casino", "wpt"])
def test_published_assets(name):
    manifest = json.loads((transcribe.ROOT / "docs" / "speech-sources.json").read_text())
    recording, _ = speech.index(hosted.EXPORTS, name)
    assert manifest[name].items() <= recording.items()
    last = 0
    for segment in recording["segments"]:
        assert last <= segment["start_seconds"] < segment["end_seconds"] <= recording["duration"]
        assert segment["text"].strip() and segment["translation"].strip()
        last = segment["start_seconds"]
    assert last > recording["duration"] * 0.9
    for prompts in recording["questions"].values():
        for question in prompts:
            docs = speech.search(hosted.EXPORTS, name, question, name in speech.ADULT)
            assert 1 <= len(docs) <= 3
            assert all(d["source"].startswith(recording["source"] + "&t=") for d in docs)
    if name == "godot":
        hits = speech.search(hosted.EXPORTS, name, "Что говорили про память?", False)
        assert any("memory leak" in d["text"] for d in hits)


def test_unrelated_passages_cannot_win_on_a_single_word():
    for question in (
        "Что говорили про выборы президента в 1820 году?",
        "Есть ли здесь фраза supernovax925?",
        "В чем разница между C++ и Паскалем?",
    ):
        for recording in ("casino", "godot", "wpt"):
            assert not speech.search(hosted.EXPORTS, recording, question, True)
    hits = speech.search(hosted.EXPORTS, "godot", "Зачем нужен пул объектов?", False)
    assert hits and all("object pooling" in hit["text"] for hit in hits)


@pytest.mark.parametrize(
    "question,start,word",
    [
        ("Кто собрал стрит на ривере?", 163.25, "Broadway"),
        ("Сколько фишек в банке?", 197, "800,000"),
        ("Когда он сбросил карты?", 424.94, "folded"),
        ("When did he fold?", 424.94, "folded"),
        ("Когда Иэн сделал фолд?", 424.94, "folded"),
    ],
)
def test_poker_broadcast(monkeypatch, question, start, word):
    body = {"domain": "speech", "recording": "wpt", "question": question}
    calls = []

    def pick(*args):
        calls.append(args)
        return {0}

    monkeypatch.setattr(hosted.inference, "select_evidence", pick)
    assert client.post("/v1/ask", json=body).json()["sources"] == []
    assert not calls
    result = client.post("/v1/ask", json=body | {"mature": True}).json()
    [doc] = result["sources"]
    assert doc["start_seconds"] == start and word in doc["text"]
    assert doc["source"] == f"https://www.youtube.com/watch?v=InFMhKlDIxU&t={int(start)}s"
    assert doc["author"] == "World Poker Tour" and doc["translation"] in result["answer"]
    assert not speech.search(hosted.EXPORTS, "casino", "McKeehen", True)


def test_commons_review_exception_only_applies_to_one_recording():
    manifest = json.loads((transcribe.ROOT / "docs" / "speech-sources.json").read_text())
    spec = manifest["wpt"]
    transcribe.validate_license(spec, "")
    for field in ("author", "audio", "source", "original", "license_url"):
        with pytest.raises(ValueError):
            transcribe.validate_license(spec | {field: "https://invalid.test/file.webm"}, "")
    with pytest.raises(ValueError):
        transcribe.validate_license(spec, "All rights reserved")
    with pytest.raises(ValueError):
        transcribe.validate_license(manifest["casino"], "")
