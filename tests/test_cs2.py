import json
from zipfile import ZipFile

import pytest

from riverscope import cs2


def test_archive_rejects_corruption_and_repairs_cache(tmp_path, monkeypatch):
    archive = tmp_path / "demo.zip"
    data = tmp_path / "out"
    payload = tmp_path / "example"
    payload.write_bytes(b"correct")
    with ZipFile(archive, "w") as z:
        z.writestr("cs2rb_v1/SHA256SUMS.txt", f"{cs2.sha256(payload)}  states/example\n")
        z.write(payload, "cs2rb_v1/states/example")
    monkeypatch.setattr(cs2, "ARCHIVE_SHA256", cs2.sha256(archive))
    cs2.extract(archive, data)
    cached = data / "states" / "example"
    cached.write_bytes(b"corrupt")
    cs2.extract(archive, data)
    assert cached.read_bytes() == payload.read_bytes()
    archive.write_bytes(b"truncated")
    with pytest.raises(ValueError, match="archive"):
        cs2.extract(archive, data)


def make_data(directory, db, *, duplicate=False):
    """One win after two observed 1v3 states. A loss with the same split is excluded."""
    states = directory / "states"
    states.mkdir()
    counts = {"states": 4, "rounds": 2, "matches": 1, "recordings": 1}
    (directory / "dataset_manifest.json").write_text(
        json.dumps({"totals": counts, "per_map": {"de_mirage": counts}})
    )
    (directory / "geometry.json").write_text(
        json.dumps({"maps": {"de_mirage": {"centers": {"A": [5, 5], "B": [5, 7]}}}})
    )
    db.execute("""
        CREATE TABLE fixture AS SELECT 'de_mirage' AS map_name, 42 AS match_id, 3 AS demo_id,
            n AS round_num, t AS tick, n = 1 AS label_ct, 'time_ran_out' AS win_reason,
            1 AS ct_alive, IF(t=10, 4, 3) AS t_alive, t AS elapsed_s,
            0 AS planted, 0 AS site_a, 0 AS site_b
        FROM (VALUES (1,10),(1,15),(1,20),(2,15)) AS times(n,t)
    """)
    if duplicate:
        db.execute("UPDATE fixture SET tick=15 WHERE tick=20")
    players = ", ".join(
        f"{i} AS p{i}_x, {10 - i} AS p{i}_y, 0.5 AS p{i}_hp, "
        f"({i}=0 OR ({i} >= 5 AND {i} < 5+t_alive)) AS p{i}_alive"
        for i in range(10)
    )
    db.execute(
        f"COPY (SELECT *, {players} FROM fixture) TO ? (FORMAT PARQUET)",
        [str(states / "de_mirage.parquet")],
    )
    db.execute(
        """
        COPY (SELECT map_name, match_id, demo_id, round_num, label_ct, win_reason,
              count(*) AS v1_states FROM fixture GROUP BY ALL)
        TO ? (FORMAT PARQUET)
    """,
        [str(directory / "rounds.parquet")],
    )


def test_query_winning_side_only_and_round_trip_id(tmp_path, monkeypatch):
    monkeypatch.setattr(cs2, "FILES", {"de_mirage": "Mirage"})
    with cs2.connect() as db:
        make_data(tmp_path, db)
        counts = cs2.index(db, tmp_path)
    assert counts["clutches"] == 1
    (row,) = cs2.search_rounds(tmp_path, "Mirage 1v3")
    assert row["side"] == row["winner"] == "CT"
    assert row["start"] == 1
    assert [len(frame["t"]) for frame in row["frames"]] == [4, 3, 3]
    assert row["frames"][0]["ct"] == [[5, 5, 50]]
    assert row["sites"]["B"][1] < row["sites"]["A"][1]
    assert cs2.search_rounds(tmp_path, row["id"]) == [row]
    (other,) = cs2.search_rounds(tmp_path, "1 против 4")
    assert other["start"] == 0
    assert cs2.search_rounds(tmp_path, other["id"]) == [other]
    assert cs2.search_rounds(tmp_path, "1v5") == []
    assert cs2.search_rounds(tmp_path, "Mirage 1v6") == []
    assert cs2.search_rounds(tmp_path, "unknown") == []
    with pytest.raises(ValueError, match="limit"):
        cs2.search_rounds(tmp_path, "1v3", 101)


def test_duplicate_tick_blocks_publication(tmp_path, monkeypatch):
    monkeypatch.setattr(cs2, "FILES", {"de_mirage": "Mirage"})
    with cs2.connect() as db:
        make_data(tmp_path, db, duplicate=True)
        with pytest.raises(ValueError, match="repeated ticks"):
            cs2.index(db, tmp_path)
    assert not (tmp_path / "index.parquet").exists()
