import hashlib
import json
import os
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo

from riverscope.ledger import ingest, summary, verify

STAMP = "2026-12-23T11:03:20.816935Z"


def artifact(root, name="report.xlsx", body=b"fixture", **overrides):
    (root / name).write_bytes(body)
    sidecar = root / f"{name}.json"
    record = {
        "source": "pgcb",
        "path": name,
        "bytes": len(body),
        "sha256": hashlib.sha256(body).hexdigest(),
        "url": f"https://gamingcontrolboard.pa.gov/{name}",
        "fetched_at": STAMP,
        **overrides,
    }
    sidecar.write_text(json.dumps(record))
    return sidecar


@pytest.mark.parametrize(
    "change",
    [
        {"path": "../report.xlsx"},
        {"path": "/tmp/report.xlsx"},
        {"path": "other.xlsx"},
        {"path": "bad\\name"},
        {"url": "file:///tmp/sensitive"},
        {"url": "https://127.0.0.1/"},
        {"url": "https://zenodo.org.evil.com/file"},
        {"url": "https://a:b@zenodo.org/file"},
        {"url": "https://zenodo.org/file?token=secret"},
        {"url": "https://www.youtube.com/feeds/videos.xml"},
        {"fetched_at": "2025-02-03"},
        {"sha256": "f" * 64},
        {"bytes": 9},
        {"bytes": True},
    ],
)
def test_rejects_untrusted_manifests(tmp_path, change):
    with pytest.raises(ValueError):
        verify(artifact(tmp_path, **change))


def test_wikimedia_payload_must_match_both_checks(tmp_path):
    name = "photo.jpg"
    sidecar = artifact(
        tmp_path,
        name,
        b"image",
        url="https://upload.wikimedia.org/wikipedia/commons/a/ab/Photo.jpg",
    )
    assert verify(sidecar)["bytes"] == 5
    (tmp_path / name).write_bytes(b"other")
    with pytest.raises(ValueError, match="SHA-256"):
        verify(sidecar)
    (tmp_path / name).write_bytes(b"truncated")
    with pytest.raises(ValueError, match="Size"):
        verify(sidecar)


def test_manifest_requires_its_own_regular_payload(tmp_path):
    sidecar = artifact(tmp_path)
    assert verify(sidecar)["bytes"] == 7
    payload = tmp_path / "report.xlsx"
    real = payload.rename(tmp_path / "other")
    payload.symlink_to(real)
    with pytest.raises(ValueError, match="regular sibling"):
        verify(sidecar)


@pytest.fixture
def dsn():
    base = os.getenv("RIVERSCOPE_TEST_DSN")
    if not base:
        pytest.skip("set RIVERSCOPE_TEST_DSN to run the PostgreSQL integration tests")
    name = "rs_test_" + uuid4().hex
    schema = sql.Identifier(name)
    with psycopg.connect(base, autocommit=True) as db:
        db.execute(sql.SQL("CREATE SCHEMA {}").format(schema))
        try:
            yield make_conninfo(base, options=f"-csearch_path={name}")
        finally:
            db.execute(sql.SQL("DROP SCHEMA {} CASCADE").format(schema))


def test_database_resume_and_revision(dsn, tmp_path):
    artifact(tmp_path, "a.pdf")
    artifact(tmp_path, "b.pdf", bytes=123)
    (tmp_path / "x.part.json").write_text("incomplete")
    with pytest.raises(ValueError, match="b.pdf"):
        ingest(dsn, [tmp_path])
    assert summary(dsn) == {
        "files": 1,
        "versions": 1,
        "revisions": 0,
        "bytes": 7,
        "stats": {},
    }

    artifact(tmp_path, "b.pdf")
    ingest(dsn, [tmp_path])
    ingest(dsn, [tmp_path])
    assert summary(dsn)["versions"] == 2
    artifact(tmp_path, "a.pdf", b"revised report", fetched_at="2026-12-24T00:00:00Z")
    ingest(dsn, [tmp_path])
    # Replaying the older manifest cannot replace a more recent correction.
    ingest(dsn, [artifact(tmp_path, "a.pdf")])
    assert summary(dsn) == {
        "files": 2,
        "versions": 3,
        "revisions": 1,
        "bytes": 7 + len(b"revised report"),
        "stats": {},
    }


def test_stats_only_publish_offline_counters(dsn, tmp_path):
    stats = {
        "rows": 9,
        "unique": 8,
        "duplicates": 1,
        "rejected": 0,
        "bytes": 56,
        "seconds": 2.5,
        "processed_at": STAMP,
        "untrusted": "/private/path",
    }
    export = tmp_path / "poker.json"
    export.write_text(json.dumps({"stats": stats, "hands": ["irrelevant"]}))
    (tmp_path / "youtube-poker.json").write_text("must never parse")
    ingest(dsn, [], tmp_path)
    stats.update(rows=4, processed_at="2026-12-22T01:00:00Z")
    export.write_text(json.dumps({"stats": stats}))
    ingest(dsn, [], tmp_path)
    result = summary(dsn)
    assert list(result["stats"]) == ["poker"]
    assert result["stats"]["poker"]["rows"] == 9
    assert "/private" not in json.dumps(result)
    with psycopg.connect(dsn) as db:
        saved = db.execute("SELECT stats FROM riverscope_exports").fetchone()[0]
        assert set(saved) == set(stats) - {"untrusted"}


def test_interrupted_import_keeps_completed_files(dsn, tmp_path, monkeypatch):
    first = artifact(tmp_path, "a.pdf")
    second = artifact(tmp_path, "b.pdf")

    def interrupted(path):
        if path == second:
            raise KeyboardInterrupt
        return verify(path)

    with monkeypatch.context() as patch:
        patch.setattr("riverscope.ledger.verify", interrupted)
        with pytest.raises(KeyboardInterrupt):
            ingest(dsn, [first, second])
    assert summary(dsn)["files"] == 1
    ingest(dsn, [first, second])
    result = summary(dsn)
    assert result["files"] == result["versions"] == 2
