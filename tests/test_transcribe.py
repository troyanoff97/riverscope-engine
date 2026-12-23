from types import SimpleNamespace

from riverscope.transcribe import passages, recognize


def test_keeps_absolute_time_and_pauses():
    assert list(passages([(3, 4, " A"), (4, 5, " word."), (9, 11, " Hello")])) == [
        (3, 5, "A word."),
        (9, 11, "Hello"),
    ]
    assert list(passages([])) == []
    assert list(passages([(0, 0, " Noise")])) == []
    assert list(passages([(0, 12, " One."), (12, 16, " Two")]))[1] == (12, 16, "Two")


def test_uses_word_timestamps_and_voice_detection(tmp_path):
    def decode(path, **options):
        assert path.endswith("fixture.wav")
        assert options["language"] == "ru" and options["vad_filter"] and options["word_timestamps"]
        words = [SimpleNamespace(start=42.4, end=44.1, word=" Начало")]
        return [SimpleNamespace(words=words)], None

    model = SimpleNamespace(transcribe=decode)
    assert list(recognize(model, tmp_path / "fixture.wav", "ru")) == [(42.4, 44.1, "Начало")]
