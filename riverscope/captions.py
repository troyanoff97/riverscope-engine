"""Local WebVTT / SRT passages for recordings whose rights the operator controls."""

import argparse
import html
import itertools
import os
import re
import sqlite3
from contextlib import closing
from pathlib import Path

DB = "captions.sqlite3"
UUID = r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}"
RECORDINGS = {
    "youtube": r"https://(?:www\.)?youtube\.com/watch\?v=([a-zA-Z0-9_-]{11})",
    "kick": rf"https://kick\.com/(?:[a-zA-Z0-9_-]{{1,100}}/videos|video)/({UUID})",
}
TOPICS = ("cs2", "poker", "casino")
TIME = r"(?:(?:[0-9]{2,4}):)?[0-5][0-9]:[0-5][0-9][.,][0-9]{3}"
TIMING = re.compile(rf"({TIME})\s+-->\s+({TIME})(?:\s+[^\s:]+:\S+)*")
MARKUP = re.compile(rf"<(?:/?[a-zA-Z][^<>]*|{TIME})>")


def recording(provider, source):
    match = re.fullmatch(RECORDINGS[provider], source)
    if not match:
        raise ValueError("Expected a canonical HTTPS recording URL for the selected platform")
    return provider + "-" + (match[1].lower() if provider == "kick" else match[1])


def milliseconds(value):
    hours, minutes, seconds, ms = re.split(r"[:,.]", value if value.count(":") == 2 else "00:" + value)
    return ((int(hours) * 60 + int(minutes)) * 60 + int(seconds)) * 1000 + int(ms)


def passages(path):
    """Group nearby cues without cutting speech or inventing finer-grained timestamps."""
    if not path.is_file() or path.suffix.lower() not in (".vtt", ".srt"):
        raise ValueError("Expected an SRT or WebVTT file")
    previous = -1
    seen = set()
    first = last = 0
    text = ""
    with path.open(encoding="utf-8-sig") as stream:
        for blank, block in itertools.groupby(stream, key=lambda line: not line.strip()):
            if blank:
                continue
            lines = [line.strip() for line in block]
            if re.match(r"^(?:WEBVTT|NOTE|STYLE|REGION)(?:\s|$)", lines[0]) and not any(
                "-->" in line for line in lines
            ):
                continue
            offset = 0 if "-->" in lines[0] else 1
            timing = TIMING.fullmatch(lines[offset]) if offset < len(lines) else None
            body = " ".join(lines[offset + 1 :])
            if not timing or "-->" in body or "\x00" in body:
                raise ValueError("Malformed subtitle cue or missing blank line")
            start, end = map(milliseconds, timing.groups())
            cue = " ".join(html.unescape(MARKUP.sub("", body)).split())
            if start < previous or not start < end <= start + 40000 or not 0 < len(cue) <= 600:
                raise ValueError(
                    "Expected ordered, nonempty cues of at most 40 seconds and 600 characters"
                )
            if start != previous:
                seen.clear()
                previous = start
            if (end, cue) in seen:
                continue
            seen.add((end, cue))
            if text and (start - last > 3000 or end - first > 40000 or len(text) + len(cue) + 1 > 600):
                yield first, last, text
                text = ""
            if not text:
                first, last, text = start, end, cue
            else:
                last = max(last, end)
                text += " " + cue
    if not text:
        raise ValueError("No subtitle cues found")
    yield first, last, text


def ensure_table(db):
    db.execute("""CREATE VIRTUAL TABLE IF NOT EXISTS captions USING fts5(
        text, title, channel, recording UNINDEXED, source UNINDEXED, provider UNINDEXED,
        topic UNINDEXED, mature UNINDEXED, start_ms UNINDEXED, end_ms UNINDEXED,
        sequence UNINDEXED
    )""")
    db.execute("""CREATE TABLE IF NOT EXISTS speech_chunks (
        recording TEXT NOT NULL, start_ms INTEGER NOT NULL, end_ms INTEGER NOT NULL,
        PRIMARY KEY(recording, start_ms)
    )""")


def validate_labels(title, channel):
    if any(not s or not s.isprintable() or len(s) > 300 for s in (title, channel)):
        raise ValueError("Expected printable title and channel up to 300 characters")


def replace(data, args):
    key = recording(args.provider, args.source)
    if args.delete:
        if args.path:
            raise ValueError("Do not supply a file when deleting")
        if not (data / DB).is_file():
            return 0
    else:
        if not (args.rights_confirmed and args.path and args.topic and args.title and args.channel):
            raise ValueError("Import needs a file, --rights-confirmed, --topic, --title and --channel")
        validate_labels(args.title, args.channel)
    data.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(data / DB)) as db, db:
        ensure_table(db)
        db.execute("DELETE FROM speech_chunks WHERE recording=?", (key,))
        deleted = db.execute("DELETE FROM captions WHERE recording=?", (key,)).rowcount
        if args.delete:
            return deleted
        # Parsing happens inside the transaction so a late malformed cue restores the old index.
        base = args.title, args.channel, key, args.source, args.provider, args.topic, args.mature
        return db.executemany(
            "INSERT INTO captions VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            ((text, *base, start, end, i) for i, (start, end, text) in enumerate(passages(args.path))),
        ).rowcount


def search(
    data: Path,
    terms: list[str],
    limit: int,
    *,
    provider: str | None = None,
    topic: str | None = None,
    mature: bool = False,
) -> list[dict]:
    path = data / DB
    if not path.is_file() or limit <= 0:
        return []
    filters, args = [], []
    if provider:
        filters.append("provider=?")
        args.append(provider)
    if topic:
        filters.append("topic=?")
        args.append(topic)
    if not mature:
        filters.append("mature=0 AND topic!='casino'")
    if terms:
        words = re.findall(r"[^\W_]+", " ".join(terms))
        if not words:
            return []
        filters.append("captions MATCH ?")
        args.append(" AND ".join(f'"{word}"*' for word in dict.fromkeys(words)))
    where = " AND ".join(filters) or "1"
    order = "bm25(captions, 4, 1, 1), " if terms else ""
    query = f"SELECT * FROM captions WHERE {where} ORDER BY {order}recording, sequence LIMIT ?"
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        results = []
        for row in db.execute(query, (*args, limit)):
            source = row["source"]
            if row["provider"] == "youtube":
                source += f"&t={row['start_ms'] // 1000}s"
            elif row["provider"] == "kick" and "/videos/" in source:
                source += f"?t={row['start_ms'] // 1000}"
            results.append(
                {
                    "id": f"caption-{row['recording']}-{row['sequence']}",
                    "kind": "caption",
                    "provider": row["provider"],
                    "topic": row["topic"],
                    "title": row["title"],
                    "channel": row["channel"],
                    "text": row["text"],
                    "source": source,
                    "start_seconds": row["start_ms"] / 1000,
                    "end_seconds": row["end_ms"] / 1000,
                }
            )
        return results


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("path", nargs="?", type=Path)
    parser.add_argument("--provider", required=True, choices=RECORDINGS)
    parser.add_argument("--source", required=True)
    parser.add_argument("--topic", choices=TOPICS)
    parser.add_argument("--title", type=str.strip)
    parser.add_argument("--channel", type=str.strip)
    parser.add_argument(
        "--mature", action="store_true", help="Hide these captions until age confirmation"
    )
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--rights-confirmed", action="store_true", help="I can index this transcript")
    action.add_argument("--delete", action="store_true", help="Remove this recording from the index")
    args = parser.parse_args()
    try:
        count = replace(Path(os.getenv("RIVERSCOPE_DATA", "data")), args)
    except (OSError, ValueError, sqlite3.Error) as exc:
        parser.error(str(exc))
    print(f"{'Removed' if args.delete else 'Indexed'} {count} passages")


if __name__ == "__main__":
    main()
