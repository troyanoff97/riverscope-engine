"""Index an authorized encoder's completed WAV chunks in the local speech archive."""

import argparse
import os
import re
import sqlite3
import sys
import time
import wave
from contextlib import closing
from pathlib import Path

from . import captions, transcribe


def duration_ms(path):
    with wave.open(str(path), "rb") as wav:
        frames = wav.getnframes()
        rate = wav.getframerate()
        if not 0 < frames <= 300 * rate or path.stat().st_size > 64 << 20:
            raise ValueError("Expected a WAV of at most 5 minutes and 64 MiB")
        wav.setpos(frames - 1)
        if len(wav.readframes(1)) != wav.getsampwidth() * wav.getnchannels():
            raise ValueError("Truncated WAV")
        return (frames * 1000 + rate - 1) // rate


def append(db, base, path, offset, duration, model, language):
    rows = []
    previous = -1
    for start, end, text in transcribe.recognize(model, path, language):
        start, end = round(start * 1000), min(round(end * 1000), duration)
        text = " ".join(text.split())
        if (
            start < previous
            or not 0 <= start < end <= start + 40000
            or not 0 < len(text) <= 600
            or "\0" in text
        ):
            raise ValueError("Invalid speech interval or text")
        previous = start
        # Sort late arrivals by their broadcast offset, including multiple cues per chunk.
        sequence = f"{offset:013d}-{len(rows):06d}"
        rows.append((text, *base, offset + start, offset + end, sequence))

    key = base[2]
    with db:
        # Keep the writer lock short. Silence also needs a durable checkpoint.
        db.execute("BEGIN IMMEDIATE")
        existing = db.execute(
            "SELECT start_ms FROM speech_chunks WHERE recording=? AND start_ms<? AND end_ms>?",
            (key, offset + duration, offset),
        ).fetchone()
        if existing:
            if existing[0] == offset:
                return
            raise ValueError("Chunk overlaps an already indexed interval")
        db.execute("INSERT INTO speech_chunks VALUES (?,?,?)", (key, offset, offset + duration))
        db.executemany("INSERT INTO captions VALUES (?,?,?,?,?,?,?,?,?,?,?)", rows)
    print(f"{path.name}: {len(rows)} passages", flush=True)


def watch(data, args):
    key = captions.recording(args.provider, args.source)
    captions.validate_labels(args.title, args.channel)
    if not args.spool.is_dir():
        raise ValueError("Expected an existing audio spool directory")
    base = args.title, args.channel, key, args.source, args.provider, args.topic, args.mature
    data.mkdir(parents=True, exist_ok=True)
    model = None
    with closing(sqlite3.connect(data / captions.DB)) as db:
        captions.ensure_table(db)
        old = db.execute(
            "SELECT title, channel, recording, source, provider, topic, mature FROM captions "
            "WHERE recording=? LIMIT 1",
            (key,),
        ).fetchone()
        if old and (
            old != base
            or not db.execute("SELECT 1 FROM speech_chunks WHERE recording=?", (key,)).fetchone()
        ):
            raise ValueError("Existing transcript or changed metadata. Check the recording first.")
        while True:
            failed = False
            files = sorted(
                (int(p.stem) * 1000, p)
                for p in args.spool.glob("*.wav")
                if re.fullmatch(r"0|[1-9][0-9]{0,8}", p.stem) and not p.is_symlink() and p.is_file()
            )
            for offset, path in files:
                if db.execute(
                    "SELECT 1 FROM speech_chunks WHERE recording=? AND start_ms=?", (key, offset)
                ).fetchone():
                    continue
                try:
                    duration = duration_ms(path)
                    if model is None:
                        model = transcribe.load_model()
                    append(db, base, path, offset, duration, model, args.language)
                except (OSError, EOFError, wave.Error, ValueError, RuntimeError, sqlite3.Error) as exc:
                    print(f"{path.name}: {exc}", file=sys.stderr)
                    failed = True
            if args.once:
                if failed:
                    raise ValueError("Some chunks failed. Fix and retry the same command.")
                return
            time.sleep(5)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("spool", type=Path)
    parser.add_argument("--provider", required=True, choices=captions.RECORDINGS)
    parser.add_argument("--source", required=True, help="Canonical recording URL for citations")
    parser.add_argument("--topic", required=True, choices=captions.TOPICS)
    parser.add_argument("--title", type=str.strip, required=True)
    parser.add_argument("--channel", type=str.strip, required=True)
    parser.add_argument("--language", help="Whisper language code, e.g. ru or en")
    parser.add_argument("--mature", action="store_true")
    parser.add_argument("--rights-confirmed", action="store_true", required=True)
    parser.add_argument("--once", action="store_true", help="Process all available chunks and exit")
    args = parser.parse_args()
    try:
        watch(Path(os.getenv("RIVERSCOPE_DATA", "data")), args)
    except KeyboardInterrupt:
        raise SystemExit(130) from None
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
