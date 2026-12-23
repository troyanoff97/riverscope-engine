"""Speech recognition for rights-cleared audio, isolated from the query server."""

import json
import os
import tempfile
import urllib.request
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj

MODEL = "Systran/faster-whisper-small"
REVISION = "536b0662742c02347bc0e980a01041f333bce120"
ROOT = Path(__file__).resolve().parents[1]


def load_model():
    from faster_whisper import WhisperModel
    from faster_whisper.utils import download_model

    path = os.getenv("RIVERSCOPE_WHISPER") or download_model("small", revision=REVISION)
    return WhisperModel(path, device="cpu", compute_type="int8", cpu_threads=4)


def passages(words):
    """Keep the first and last audio offsets, including pauses removed by VAD."""
    start = end = 0
    text = ""
    for begin, stop, word in words:
        if not word.strip():
            continue
        if text and (
            begin - end > 1.8
            or stop - start > 22
            or len(text + word) > 460
            or (end - start >= 10 and text.rstrip().endswith((".", "?", "!", "。")))
        ):
            if end > start:
                yield start, end, text.strip()
            text = ""
        if not text:
            start = begin
        text += word
        end = stop
    if text and end > start:
        yield start, end, text.strip()


def recognize(model, path: Path, language: str | None):
    segments, _ = model.transcribe(
        str(path),
        language=language,
        beam_size=3,
        vad_filter=True,
        condition_on_previous_text=False,
        word_timestamps=True,
    )
    yield from passages(
        (word.start, word.end, word.word) for segment in segments for word in segment.words
    )


def validate_license(spec, copyright_tag):
    # The WPT WebM has no embedded license. The Commons review covers this
    # exact copy, whose SHA-256 is verified before reading any media.
    if spec["audio"].endswith(".webm"):
        name = "Incredibly_Unbelievable_Fold_on_the_World_Poker_Tour.webm"
        if (
            spec["original"] == "https://commons.wikimedia.org/wiki/File:" + name
            and spec["audio"] == "https://upload.wikimedia.org/wikipedia/commons/f/fd/" + name
            and spec["license_url"] == "https://creativecommons.org/licenses/by/3.0/"
            and spec["source"] == "https://www.youtube.com/watch?v=InFMhKlDIxU"
            and spec["author"] == "World Poker Tour"
            and not copyright_tag
        ):
            return
    elif copyright_tag.replace("http:", "https:").rstrip("/").endswith(spec["license_url"].rstrip("/")):
        return
    raise ValueError("Check source license")


def build(recording, output, model, directory):
    """Build public site assets only from reviewed, checksum-pinned originals."""
    import av

    manifest = json.loads((ROOT / "docs/speech-sources.json").read_text(encoding="utf-8"))
    spec = manifest[recording]
    path = directory / (recording + Path(spec["audio"]).suffix)
    if not path.exists():
        request = urllib.request.Request(
            spec["audio"],
            headers={"User-Agent": "RiverScope/1.0 (https://github.com/troyanoff97/riverscope-engine)"},
        )
        with urllib.request.urlopen(request, timeout=90) as source, path.open("wb") as audio:
            copyfileobj(source, audio)
    with path.open("rb") as audio:
        if file_digest(audio, "sha256").hexdigest() != spec["sha256"]:
            raise ValueError(
                "New audio version, review its origin, timing and license before publishing"
            )
    with av.open(str(path)) as audio:
        validate_license(spec, audio.metadata.get("copyright", ""))
        duration = audio.duration / av.time_base
    rows = [
        {"start_seconds": start, "end_seconds": min(stop, duration), "text": text}
        for start, stop, text in recognize(model, path, spec["language"])
    ]
    if len(rows) < 10 or rows[-1]["end_seconds"] < duration * 0.9:
        raise ValueError("Speech build incomplete")
    last = -1
    for seg in rows:
        if not last <= seg["start_seconds"] < seg["end_seconds"] <= duration or not seg["text"]:
            raise ValueError("Invalid transcript timing")
        last = seg["start_seconds"]
    record = dict(spec, id=recording, duration=duration, model=MODEL, revision=REVISION, segments=rows)
    output.mkdir(parents=True, exist_ok=True)
    out = output / f"{recording}.json"
    tmp = out.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out)
    print(f"{recording} · {len(rows)} passages · {duration:.1f} seconds")


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("recording", choices=("casino", "godot", "wpt"))
    parser.add_argument("--output", type=Path, default=ROOT / "web/data/speech")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as directory:
        build(args.recording, args.output, load_model(), Path(directory))


if __name__ == "__main__":
    main()
