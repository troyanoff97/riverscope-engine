import sys

import pytest

from riverscope import captions

YOUTUBE = "https://www.youtube.com/watch?v=abcdefghijk"
KICK = "https://kick.com/example/videos/01234567-89ab-cdef-0123-456789abcdef"
VTT = """\ufeffWEBVTT
Kind: captions

NOTE local test
Do not index me

cue-a
00:05.500 --> 00:09.000 align:start position:0%
<v Coach><b>Выход</b> на точку &amp; обмен.

00:09.500 --> 00:11.000
<i>Берём раунд.</i>

00:09.500 --> 00:11.000
Берём раунд.

00:50.000 --> 00:54.250
Следующий раунд.
"""
SRT = """1
01:02:03,100 --> 01:02:05,000
Flop
and turn.

2
01:02:05,000 --> 01:02:06,000
River!
"""


@pytest.fixture
def run(monkeypatch, tmp_path):
    monkeypatch.setenv("RIVERSCOPE_DATA", str(tmp_path))

    def invoke(source=YOUTUBE, data=VTT, topic="cs2", extra=("--rights-confirmed",)):
        provider = "kick" if source.startswith("https://kick.com/") else "youtube"
        args = ["captions", "--provider", provider, "--source", source]
        if data is not None:
            path = tmp_path / ("local.vtt" if data.startswith("\ufeffWEBVTT") else "local.srt")
            path.write_text(data, encoding="utf-8")
            args.extend([str(path), "--topic", topic, "--channel", "Example", "--title", "Demo"])
        monkeypatch.setattr(sys, "argv", [*args, *extra])
        captions.main()

    return invoke


def test_timed_evidence(run, tmp_path):
    assert captions.search(tmp_path, [], 10) == []
    run()
    run()
    first, second = captions.search(tmp_path, [], 10)
    assert first["kind"] == "caption"
    assert first["source"] == YOUTUBE + "&t=5s"
    assert first["channel"] == "Example" and first["title"] == "Demo"
    assert first["text"] == "Выход на точку & обмен. Берём раунд."
    assert first["start_seconds"] == 5.5 and first["end_seconds"] == 11
    assert first["id"] != second["id"]
    assert captions.search(tmp_path, ["следующий"], 1) == [second]
    assert captions.search(tmp_path, ["след", "раунд"], 1) == [second]
    assert captions.search(tmp_path, ["выход", "след"], 2) == []
    assert captions.search(tmp_path, ["example"], 1, provider="youtube", topic="cs2")
    assert captions.search(tmp_path, ["выход"], 2, topic="poker") == []
    assert captions.search(tmp_path, ['" NEAR() ***'], 1) == []
    assert captions.search(tmp_path, ["***"], 1) == []


def test_atomic_replace_and_remove(run, tmp_path):
    run()
    run(KICK, SRT, "poker")
    [kick] = captions.search(tmp_path, ["flop"], 2, provider="kick")
    assert kick["source"] == KICK + "?t=3723" and kick["text"] == "Flop and turn. River!"
    assert (kick["start_seconds"], kick["end_seconds"]) == (3723.1, 3726)
    before = captions.search(tmp_path, [], 10)
    with pytest.raises(SystemExit):
        run(data=VTT.replace("Выход", "Старт") + "\n99:99.999 --> 00:15.000\nBad")
    assert captions.search(tmp_path, [], 10) == before
    run(YOUTUBE.replace("www.", ""), SRT, "poker")
    assert captions.search(tmp_path, ["раунд"], 1) == []
    assert len(captions.search(tmp_path, ["river"], 10)) == 2
    run(YOUTUBE, None, extra=("--delete",))
    assert captions.search(tmp_path, [], 10) == [kick]


def test_legacy_kick_link_preserves_numeric_range(run, tmp_path):
    legacy = KICK.replace("example/videos/", "video/")
    run(legacy, SRT, "poker")
    [doc] = captions.search(tmp_path, ["flop"], 1)
    assert doc["source"] == legacy
    assert (doc["start_seconds"], doc["end_seconds"]) == (3723.1, 3726)


def test_rights_and_age_gate(run, tmp_path):
    with pytest.raises(SystemExit):
        run(extra=())
    assert not (tmp_path / captions.DB).exists()
    run(extra=("--rights-confirmed", "--mature"))
    run(KICK, SRT, "casino")
    assert captions.search(tmp_path, [], 5) == []
    assert captions.search(tmp_path, ["flop"], 1) == []
    assert len(captions.search(tmp_path, [], 5, mature=True)) == 3


@pytest.mark.parametrize(
    "source",
    [
        "https://www.youtube.com.attacker.test/watch?v=abcdefghijk",
        "https://kick.com/me/videos/not-a-uuid",
        "https://kick.com/streamer",
        YOUTUBE + "&other=1",
        YOUTUBE.replace("https://", "https://example@"),
        YOUTUBE.replace("https", "http"),
        KICK.replace("example", ".."),
    ],
)
def test_invalid_recordings(run, source):
    with pytest.raises(SystemExit):
        run(source)


@pytest.mark.parametrize(
    "body",
    [
        "WEBVTT\n",
        SRT.replace("\n\n", "\n"),
        SRT.replace("01:02:05,000", "01:02:02,000"),
        SRT.replace("River!", "a" * 601),
        SRT.replace("01:02:06,000", "01:05:06,000"),
        SRT.replace("River!", "<i></i>"),
    ],
)
def test_refuse_incomplete_cues(run, body):
    with pytest.raises(SystemExit):
        run(data=body)


def test_passage_bounds(tmp_path):
    path = tmp_path / "recording.vtt"
    path.write_text(
        "WEBVTT\n\n"
        + "\n\n".join(
            f"00:{i:02d}.000 --> 00:{i + 9:02d}.000\n" + ("a" * (599 if i == 50 else 4))
            for i in range(0, 51, 10)
        )
    )
    spans = list(captions.passages(path))
    assert [(start, end) for start, end, _ in spans] == [(0, 39000), (40000, 49000), (50000, 59000)]
