"""Record verified collector artifacts and aggregate offline export counts in PostgreSQL."""

import argparse
import hashlib
import json
import math
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import psycopg
from psycopg.types.json import Jsonb

DATASETS = ("poker", "casino", "cs2")
COUNTS = ("rows", "unique", "duplicates", "rejected", "bytes")
HOSTS = {
    "gamingcontrolboard.pa.gov",
    "opengameart.org",
    "zenodo.org",
    "upload.wikimedia.org",
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS riverscope_artifacts (
    url text NOT NULL,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    source text NOT NULL,
    filename text NOT NULL,
    size_bytes bigint NOT NULL CHECK (size_bytes > 0),
    fetched_at timestamptz NOT NULL,
    PRIMARY KEY (url, sha256)
);
CREATE TABLE IF NOT EXISTS riverscope_exports (
    dataset text PRIMARY KEY CHECK (dataset IN ('poker', 'casino', 'cs2')),
    stats jsonb NOT NULL,
    processed_at timestamptz NOT NULL
);
"""


def _timestamp(value):
    if not isinstance(value, str) or not value:
        raise ValueError("Missing timestamp")
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("Timestamp needs an explicit timezone")
    return stamp.astimezone(UTC)


def verify(sidecar: Path) -> dict:
    """Check a single sibling payload against a Go collector manifest, without HTTP."""
    if sidecar.is_symlink() or not sidecar.is_file() or sidecar.stat().st_size > 65536:
        raise ValueError("Expected a small, regular manifest")
    data = json.loads(sidecar.read_bytes())
    if not isinstance(data, dict) or not data:
        raise ValueError("Expected a manifest object")
    name, source, url, sha = (data.get(k) for k in ("path", "source", "url", "sha256"))
    size = data.get("bytes")
    if not all(isinstance(v, str) and v.isprintable() and v for v in (name, source, url, sha)):
        raise ValueError("Invalid manifest fields")
    if (
        not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,249}", name)
        or sidecar.name != name + ".json"
        or len(source) > 128
        or len(url) > 2048
        or not re.fullmatch(r"[a-f0-9]{64}", sha)
        or type(size) is not int
        or size <= 0
    ):
        raise ValueError("Invalid manifest name, digest or size")
    uri = urlsplit(url)
    if (
        uri.scheme != "https"
        or uri.netloc not in HOSTS
        or not uri.path.startswith("/")
        or uri.path.startswith("//")
        or uri.query not in ("", "download=1")
        or uri.fragment
        or "\\" in url
        or " " in url
    ):
        raise ValueError("Expected a public RiverScope archive URL")
    when = _timestamp(data.get("fetched_at"))
    payload = sidecar.with_name(name)
    if payload.is_symlink() or not payload.is_file():
        raise ValueError("Expected a regular sibling file")
    with payload.open("rb") as stream:
        if os.fstat(stream.fileno()).st_size != size:
            raise ValueError("Size mismatch")
        if hashlib.file_digest(stream, "sha256").hexdigest() != sha:
            raise ValueError("SHA-256 mismatch")
    return {
        "url": url,
        "sha256": sha,
        "source": source,
        "path": name,
        "bytes": size,
        "fetched_at": when,
    }


def _stats(raw):
    if not isinstance(raw, dict) or not all(type(raw.get(k)) is int and raw[k] >= 0 for k in COUNTS):
        raise ValueError("Invalid export counts")
    seconds = raw.get("seconds")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("Invalid export duration")
    return {
        **{k: raw[k] for k in COUNTS},
        "seconds": seconds,
        "processed_at": _timestamp(raw.get("processed_at")).isoformat(),
    }


def ingest(dsn: str, paths: list[Path], stats_dir: Path | None = None) -> None:
    """Each successful statement is a durable checkpoint. Replays recheck the local bytes."""
    with psycopg.connect(dsn, autocommit=True) as db:
        db.execute(SCHEMA)
        for path in paths:
            manifests = (
                sorted(f for f in path.glob("*.json") if not f.name.endswith(".part.json"))
                if path.is_dir()
                else [path]
            )
            if not manifests:
                raise ValueError("No manifests in the specified directory")
            for file in manifests:
                try:
                    fields = verify(file)
                except (OSError, ValueError) as exc:
                    raise ValueError(f"Invalid manifest or payload for {file.name}") from exc
                db.execute(
                    """
                    INSERT INTO riverscope_artifacts
                        (url, sha256, source, filename, size_bytes, fetched_at)
                    VALUES (%(url)s, %(sha256)s, %(source)s, %(path)s, %(bytes)s, %(fetched_at)s)
                    ON CONFLICT (url, sha256) DO UPDATE
                       SET fetched_at = excluded.fetched_at,
                           filename = excluded.filename, source = excluded.source
                     WHERE excluded.fetched_at > riverscope_artifacts.fetched_at
                    """,
                    fields,
                )
        if stats_dir is None:
            return
        for dataset in DATASETS:
            export = stats_dir / f"{dataset}.json"
            if not export.exists():
                continue
            if export.is_symlink() or not export.is_file():
                raise ValueError("Expected a regular dataset export")
            doc = json.loads(export.read_bytes())
            stats = _stats(doc.get("stats") if isinstance(doc, dict) else None)
            db.execute(
                """
                INSERT INTO riverscope_exports (dataset, stats, processed_at) VALUES (%s, %s, %s)
                ON CONFLICT (dataset) DO UPDATE
                   SET stats = excluded.stats, processed_at = excluded.processed_at
                 WHERE excluded.processed_at > riverscope_exports.processed_at
                """,
                (dataset, Jsonb(stats), stats["processed_at"]),
            )


def summary(dsn: str) -> dict:
    """Return only public counters for the latest artifact per URL and offline exports."""
    with psycopg.connect(dsn, connect_timeout=5) as db:
        files, versions, size = db.execute(
            """
            SELECT count(*) FILTER (WHERE rank = 1), count(*),
                   COALESCE(sum(size_bytes) FILTER (WHERE rank = 1), 0)::bigint
              FROM (
                  SELECT size_bytes, row_number() OVER
                          (PARTITION BY url ORDER BY fetched_at DESC, sha256) AS rank
                    FROM riverscope_artifacts
              ) versions
            """
        ).fetchone()
        rows = db.execute("SELECT dataset, stats FROM riverscope_exports ORDER BY dataset")
        stats = {key: _stats(raw) for key, raw in rows if key in DATASETS}
    return {
        "files": files,
        "versions": versions,
        "revisions": versions - files,
        "bytes": size,
        "stats": stats,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Manifest files or directories")
    parser.add_argument("--stats", type=Path, help="Offline export directory, e.g. web/data")
    args = parser.parse_args()
    dsn = os.getenv("DATABASE_URL", "")
    try:
        if args.paths or args.stats:
            ingest(dsn, args.paths, args.stats)
        print(json.dumps(summary(dsn)))
    except psycopg.Error:
        parser.exit(1, "PostgreSQL operation failed. Check connection settings and schema.\n")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
