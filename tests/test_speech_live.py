import sys
import wave

import pytest

from riverscope import captions, speech_live, streams, transcribe

YT = "https://www.youtube.com/watch?v=abcdefghijk"
KICK = "https://kick.com/example/videos/01234567-89ab-cdef-0123-456789abcdef"


def chunk(path):
    with wave.open(str(path), "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", "none"))
        wav.writeframes(bytes(64000))


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setenv("RIVERSCOPE_DATA", str(tmp_path))

    def invoke(source=YT, extra=("--rights-confirmed", "--once"), topic="cs2"):
        provider = "kick" if source.startswith("https://kick.com/") else "youtube"
        args = ["speech_live", str(tmp_path), "--provider", provider, "--source", source]
        args.extend(["--topic", topic, "--title", "Demo", "--channel", "Studio", "--language", "ru"])
        monkeypatch.setattr(sys, "argv", [*args, *extra])
        speech_live.main()

    return invoke


def test_polling_reuses_model_and_checkpoints_silence(run, tmp_path, monkeypatch):
    calls = []
    models = []
    monkeypatch.setattr(transcribe, "load_model", lambda: models.append(object()) or models[-1])

    def recognize(model, path, language):
        assert model is models[0] and language == "ru"
        calls.append(path.name)
        if path.stem != "60":
            yield 0.25, 1.9, "Выход на Mirage."

    def next_scan(_):
        if (tmp_path / "0.wav").exists():
            raise KeyboardInterrupt
        chunk(tmp_path / "0.wav")  # Late arrival, no shifting of the other timecodes.

    monkeypatch.setattr(transcribe, "recognize", recognize)
    monkeypatch.setattr(speech_live.time, "sleep", next_scan)
    chunk(tmp_path / "30.wav")
    chunk(tmp_path / "60.wav")
    chunk(tmp_path / "90.wav.part")
    with pytest.raises(SystemExit) as stop:
        run(extra=("--rights-confirmed",))
    assert stop.value.code == 130
    run()
    assert calls == ["30.wav", "60.wav", "0.wav"] and len(models) == 1
    first, second = captions.search(tmp_path, [], 10)
    assert first["start_seconds"] == 0.25
    assert second["start_seconds"] == 30.25 and second["end_seconds"] == 31.9
    assert second["source"] == YT + "&t=30s" and first["id"] != second["id"]
    assert streams.search(tmp_path, "Субтитры YouTube Mirage", 3) == [first, second]
    with pytest.raises(SystemExit):
        run(topic="casino")


def test_bad_chunk_rolls_back_and_other_offsets_survive(run, tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(transcribe, "load_model", object)

    def recognize(model, path, language):
        calls.append(path.name)
        yield 0.1, 0.9, "Финал"
        if len(calls) == 1:
            raise RuntimeError("interrupted")

    monkeypatch.setattr(transcribe, "recognize", recognize)
    chunk(tmp_path / "0.wav")
    chunk(tmp_path / "30.wav")
    with pytest.raises(SystemExit):
        run(KICK, topic="casino")
    assert captions.search(tmp_path, [], 10) == []
    [row] = captions.search(tmp_path, [], 10, mature=True)
    assert row["provider"] == "kick" and row["start_seconds"] == 30.1
    assert row["source"] == KICK + "?t=30"
    run(KICK, topic="casino")
    assert calls == ["0.wav", "30.wav", "0.wav"]
    assert len(captions.search(tmp_path, [], 10, mature=True)) == 2
    monkeypatch.setattr(sys, "argv", ["captions", "--source", KICK, "--provider", "kick", "--delete"])
    captions.main()
    run(KICK, topic="casino")
    assert calls[-2:] == ["0.wav", "30.wav"]


def test_validate_before_processing(run, tmp_path, monkeypatch):
    chunk(tmp_path / "0.wav")
    monkeypatch.setattr(transcribe, "load_model", lambda: pytest.fail("unexpected ASR"))
    with pytest.raises(SystemExit):
        run(extra=("--once",))
    with pytest.raises(SystemExit):
        run(YT + "&redirect=1")
    assert not (tmp_path / captions.DB).exists()
    path = tmp_path / "0.wav"
    path.write_bytes(path.read_bytes()[:-30])
    with pytest.raises(SystemExit):
        run()
    assert captions.search(tmp_path, [], 3) == []
