"""Offline checks. The large upstream ZIP is never required in CI."""

import json
import zipfile
from pathlib import Path

import pytest

from riverscope import poker


def _record(section, number="12345678"):
    tag = f"hand = {number}\n" if number else ""
    return f"""[{section}]
variant = 'NT'
ante_trimming_status = false
antes = [0, 0]
blinds_or_straddles = [1, 2]
min_bet = 2
starting_stacks = [100, 100]
actions = ['d dh p1 3s4s', 'd dh p2 QhQd', 'p2 cc', 'p1 cc', 'd db 7s5hTs', 'p1 cc', 'p2 cbr 2', 'p1 f']
{tag}players = ['masked_name_1', 'masked_name_2']"""


def test_resume_keeps_room_namespaces_and_deduplicates_missing_ids(tmp_path):
    archive = tmp_path / "sample.zip"
    index = tmp_path / "sample.duckdb"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("data/handhq/FTP-sample/empty.phhs", "")
        z.writestr("data/handhq/FTP-sample/a.phhs", _record(1))
        z.writestr(
            "data/handhq/PS-sample/b.phhs",
            "\n\n".join((_record(1), _record(2), _record(3, None), _record(4, None))),
        )
    with poker._open_index(index, "v2") as db, zipfile.ZipFile(archive) as z:
        poker._stream(db, z, tmp_path)
        assert db.execute("SELECT position FROM progress").fetchone() == (3,)
    with poker._open_index(index, "v2") as db, zipfile.ZipFile(archive) as z:
        poker._stream(db, z, tmp_path)
        stats = poker._summarize(db, archive.stat().st_size)
        assert stats["rows"] == 5
        assert stats["unique"] == 3
        assert stats["duplicates"] == 2
        assert stats["without_source_id"] == 1
        assert stats["rejected"] == 0
        assert stats["by_room"] == {"Full Tilt Poker": 1, "PokerStars": 2}
        db.execute("CREATE TABLE replays(id VARCHAR, payload VARCHAR)")
    assert len(poker.search(index, "PokerStars flop 7s")) == 4
    assert poker.search(index, "PokerStars river 7s") == []
    assert poker.search(index, "pokerstars flop as") == []
    assert len(poker.search(index, "pokerstars flop ts")) == 4
    assert poker.search(index, "no match") == []
    assert poker.search(index, "ftp-12345678")[0]["id"] == "ftp-12345678"
    hand = poker.replay(index, archive, "ftp-12345678")
    assert hand["players"] == ["Seat 1", "Seat 2"]
    assert hand["steps"][-1]["board"] == ["7s", "5h", "Ts"]
    assert "masked_name" not in json.dumps(hand)
    with pytest.raises(KeyError):
        poker.replay(index, archive, "missing")
    with pytest.raises(ValueError, match="Different PHH snapshot"):
        poker._open_index(index, "v1")


def test_rejects_bad_zip_before_replacing_published_data(tmp_path):
    archive, web = tmp_path / "bad.zip", tmp_path / "poker.json"
    archive.write_bytes(b"incomplete ")
    web.write_text("previous")
    with pytest.raises(ValueError, match="checksum"):
        poker.ingest(archive, tmp_path / "index.duckdb", web)
    assert web.read_text() == "previous"


def test_public_event_conserves_chips_and_preserves_final_call():
    data = json.loads((Path(__file__).resolve().parents[1] / "web/data/poker.json").read_text())
    counts = data["stats"]
    assert counts["rows"] == counts["unique"] + counts["duplicates"] + counts["rejected"]
    assert sum(counts["by_room"].values()) == counts["unique"]
    hands = data["hands"]
    assert {h["number"] for h in hands} == set(range(1, 86)) - {19, 70}
    for hand in hands:
        steps = hand["steps"]
        total = sum(steps[-1]["stacks"])
        assert hand["pot"] == steps[-1]["pot"]
        assert all(sum(s["stacks"]) + s["pot"] == total for s in steps[:-1])
        assert all(len(s["cards"]) == len(hand["players"]) for s in steps)
    final = hands[0]
    assert final["id"] == "wsop-85"
    assert final["winner"] == "Brian Rast"
    assert final["pot"] == 5_300_000
    assert set(final["winning_low"]) == {"4h", "3d", "8d", "2s", "7h"}
    assert final["steps"][18]["pot"] == 5_150_000
    assert final["steps"][19]["action"] == "Talal Shakerchi calls 150,000"
    assert final["steps"][-1]["stacks"] == [0, 29_700_000]


def test_interrupt_then_continue_at_the_next_member(tmp_path, monkeypatch):
    archive, index = tmp_path / "sample.zip", tmp_path / "sample.duckdb"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("data/handhq/FTP-one/a.phhs", _record(1))
        z.writestr("data/handhq/PS-two/b.phhs", _record(1))
    with poker._open_index(index, "v2") as db, zipfile.ZipFile(archive) as z:
        read = z.read

        def interrupt_second(item):
            if item.filename.endswith("b.phhs"):
                raise OSError("interrupted")
            return read(item)

        monkeypatch.setattr(z, "read", interrupt_second)
        with pytest.raises(OSError, match="interrupted"):
            poker._stream(db, z, tmp_path, batch_size=1)
        assert db.execute("SELECT position FROM progress").fetchone() == (1,)
    with poker._open_index(index, "v2") as db, zipfile.ZipFile(archive) as z:
        poker._stream(db, z, tmp_path)
        stats = poker._summarize(db, archive.stat().st_size)
        assert stats["rows"] == stats["unique"] == 2
        assert stats["duplicates"] == 0


def test_repeated_room_key_keeps_different_plays_retrievable(tmp_path):
    archive, index = tmp_path / "hands.zip", tmp_path / "local.duckdb"
    original = _record(1)
    alternative = _record(2).replace("7s5hTs", "Js5hTs")
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("data/handhq/IPN-sample/a.phhs", original + "\n\n" + alternative)
    with poker._open_index(index, "v2") as db, zipfile.ZipFile(archive) as z:
        poker._stream(db, z, tmp_path)
        stats = poker._summarize(db, archive.stat().st_size)
        assert stats["rows"] == 2
        assert stats["unique"] == stats["duplicates"] == stats["collision_keys"] == 1
        db.execute("CREATE TABLE replays(id VARCHAR, payload VARCHAR)")
    ids = [hit["id"] for hit in poker.search(index, "ipn-12345678")]
    assert ids == ["ipn-12345678", "ipn-12345678-at-0-1"]
    assert poker.replay(index, archive, ids[0])["steps"][-1]["board"][0] == "7s"
    assert poker.replay(index, archive, ids[1])["steps"][-1]["board"][0] == "Js"


def test_online_hand_without_settlement_does_not_invent_a_winner():
    partial = _record(1).partition("\n")[2].replace(", 'p2 cbr 2', 'p1 f'", "")
    hand = poker._render(partial.encode(), "ipn-12345678", "iPoker Network")
    assert hand["steps"][-1]["board"] == ["7s", "5h", "Ts"]
    assert "before settlement" in hand["steps"][-1]["action"]
    assert hand["winner"] is None
    with pytest.raises(ValueError, match="Incomplete replay"):
        poker._render(partial.encode(), "wsop-1", poker.WSOP)
