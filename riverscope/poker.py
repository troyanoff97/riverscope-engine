"""Stream the Zenodo PHH archives into a local index and export verified WSOP replays."""

import argparse
import csv
import hashlib
import json
import math
import re
import time
import tomllib
import zipfile
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
from pokerkit import CheckingOrCalling, ChipsPulling, HandHistory

WSOP = "WSOP 2023 · Event #43"
SOURCE = {"v1": "https://zenodo.org/records/10796886", "v2": "https://zenodo.org/records/13997158"}
VARIANTS = {
    "NT": "No-limit Texas Hold’em",
    "FT": "Limit Texas Hold’em",
    "PO": "Pot-limit Omaha",
    "FR": "Razz",
    "F7S": "Seven-card stud",
    "F7S/8": "Stud Hi-Lo",
    "FO/8": "Omaha Hi-Lo",
    "N2L1D": "2-7 single draw",
    "F2L3D": "2-7 triple draw",
    "FB": "Badugi",
}


def _street(variant, index):
    if variant in ("FR", "F7S", "F7S/8"):
        return ("Third", "Fourth", "Fifth", "Sixth", "Seventh")[index] + " street"
    if variant in ("N2L1D", "F2L3D", "FB"):
        return ("Before draw", "First draw", "Second draw", "Third draw")[index]
    return ("Preflop", "Flop", "Turn", "River")[index]


def _describe(action, names, bets, ops):
    who, kind, *args = action.split()
    if who == "d":
        if kind == "db":
            return None, "Deal board " + args[0]
        actor = int(args[0][1:]) - 1
        return actor, "Deal to " + names[actor]
    actor = int(who[1:]) - 1
    match kind:
        case "cbr":
            message = ("raises to " if max(bets) else "bets ") + f"{_number(float(args[0])):,}"
        case "cc":
            amount = next(op.amount for op in ops if isinstance(op, CheckingOrCalling))
            message = f"calls {amount:,}" if amount > 0 else "checks"
        case "pb":
            message = "posts the bring-in"
        case "sd":
            message = f"discards {len(args[0]) // 2}" if args else "stands pat"
        case "sm":
            message = "shows" if args else "mucks"
        case "f":
            message = "folds"
        case _:
            raise ValueError(f"Unknown PHH operation: {kind}")
    return actor, f"{names[actor]} {message}"


def _number(value):
    if not math.isfinite(value):
        return None
    return int(value) if value == int(value) else float(value)


def _render(raw, hand_id, event):
    """Build immutable frames from PokerKit's mutable state, then reconcile the payout."""
    hh = HandHistory.loads(raw.decode())
    is_wsop = event == WSOP
    names = hh.players if is_wsop else [f"Seat {i + 1}" for i in range(len(hh.starting_stacks))]
    actions = list(hh.actions)
    # PHH WSOP #85 caps a fixed-limit raise at the opponent's remaining chips.
    # PokerKit requires the full raise and refunds the excess at collection.
    if hand_id == "wsop-85" and hh.variant == "FR" and actions[18:20] == ["p2 cbr 750000", "p1 cc"]:
        hh.actions[18] = "p2 cbr 1200000"

    steps = []
    cards = [[] for _ in names]
    cursor = 0
    previous_street = 0
    payouts = []
    for state, applied in hh.state_actions:
        if applied is None:
            operation_count = len(state.operations)
            bets = list(state.bets)
            continue
        action = actions[cursor]
        cursor += 1
        stacks = list(state.stacks)
        pot = state.total_pot_amount
        if applied != action:
            # Show the effective amount as recorded in the source.
            refund = int(applied.split()[-1]) - int(action.split()[-1])
            stacks[1] += refund
            pot -= refund
        actor, label = _describe(action, names, bets, state.operations[operation_count:])
        for i, hole in enumerate(state.hole_cards):
            if hole:
                cards[i] = [repr(card) for card in hole]
        if action.startswith("d ") and state.street_index is not None:
            previous_street = state.street_index
        street = "Showdown" if " sm" in action else _street(hh.variant, previous_street)
        if not state.status:
            payouts = [op for op in state.operations if isinstance(op, ChipsPulling)]
            pot = sum(op.amount for op in payouts)
        steps.append(
            {
                "street": street,
                "action": label,
                "actor": actor,
                "pot": _number(pot),
                "cards": list(cards),
                "board": [repr(card) for row in state.board_cards for card in row],
                "stacks": [_number(v) for v in stacks],
            }
        )
        operation_count, bets = len(state.operations), list(state.bets)

    if (is_wsop and state.status) or cursor != len(actions) or not steps:
        raise ValueError(f"Incomplete replay: {hand_id}")
    if is_wsop and state.stacks != hh.finishing_stacks:
        raise ValueError(f"Final stack mismatch: {hand_id}")
    winners = [names[op.player_index] for op in payouts]
    winner = " / ".join(dict.fromkeys(winners)) or None
    best = None
    if len(payouts) == 1 and hh.variant == "FR" and any(" sm" in a for a in actions):
        best = state.get_hand(payouts[0].player_index, 0, 0)
    number = hh.hand if hh.hand is not None else hand_id
    if winner:
        steps[-1]["action"] += " · " + winner + (" wins" if len(winners) == 1 else " split the pot")
    else:
        # Some online histories end after the river card, before any payout.
        steps[-1]["action"] += " · Source ends before settlement"
    return {
        "id": hand_id,
        "number": number,
        "title": f"{event} · Hand {number}",
        "event": event,
        "date": f"{hh.year:04}-{hh.month:02}-{hh.day:02}" if hh.year else None,
        "variant": VARIANTS.get(hh.variant, hh.variant),
        "players": names,
        "winner": winner,
        "pot": steps[-1]["pot"],
        "steps": steps,
        "winning_low": [repr(c) for c in best.cards] if best else [],
    }


def _wsop_replays(archive):
    with zipfile.ZipFile(archive) as z:
        hands = []
        for name in z.namelist():
            match = re.fullmatch(r"data/wsop/2023/43/5/(\d+)\.phh", name)
            if match:
                hands.append(_render(z.read(name), f"wsop-{match[1]}", WSOP))
    return sorted(hands, key=lambda h: h["number"], reverse=True)


def _publish(dest, version, stats, hands):
    payload = {
        "source": SOURCE[version],
        "credit": "Juho Kim · A Dataset of Poker Hand Histories · PHH records indexed and adapted into replays",
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "stats": stats,
        "hands": hands,
    }
    dest = Path(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n",
        encoding="utf8",
    )
    tmp.replace(dest)


ROOMS = {
    "ABS": "Absolute Poker",
    "FTP": "Full Tilt Poker",
    "IPN": "iPoker Network",
    "ONG": "Ongame Network",
    "PS": "PokerStars",
    "PTY": "PartyPoker",
    "wsop": WSOP,
    "pluribus": "Pluribus",
    "example": "Historical examples",
}
# Match pinned source bytes before interpreting PHH; keep the published Zenodo MD5 for provenance.
SNAPSHOTS = {
    "bfefe55e138fdffae90859592d765951c0904bcf83691b9f25b3c5c7581e7363": (
        "v1",
        10_088,
        "3b14a6b733830031f2181fa28ab5dad3",
    ),
    "dc055180b907d41bdcc7f566fae8ec65af7ea1e0c513392c72569fadbe91eabe": (
        "v2",
        21_615_775,
        "0918a30f97bda0129897b7e0f1ec895a",
    ),
}
_COLUMNS = """
    id VARCHAR, member INTEGER, section INTEGER, room VARCHAR, variant VARCHAR,
    seats UTINYINT, raises UTINYINT, showdown BOOLEAN, board VARCHAR
"""
_BOARD = re.compile(rb"'d db ([2-9TJQKAcdhs?]+)'")
_HAND = re.compile(rb"\nhand = '?([a-zA-Z0-9-]+)'?\n")
_ACTIONS = re.compile(rb"\nactions = \[([^\n]+)\]\n")


def _single(name, data):
    fields = tomllib.loads(data.decode())
    actions = fields["actions"]
    room = name.split("/")[1]
    if room == "wsop":
        key = "wsop-" + str(fields["hand"])
    elif room == "pluribus":
        key = "pluribus-" + name.split("/")[2] + "-" + str(fields["hand"])
    else:
        room, key = "example", "example-" + Path(name).stem
    board = "".join(a.split()[2] for a in actions if a.startswith("d db "))
    return (
        key,
        room,
        fields["variant"],
        len(fields["starting_stacks"]),
        sum(" cbr " in a for a in actions),
        int(any(" sm" in a for a in actions)),
        board,
    )


def _member_rows(item, data):
    """Project the pinned HandHQ export's single-line fields without parsing private columns."""
    if not data:
        # The v2 archive includes one zero-byte HandHQ member and zero hands in it.
        return
    if item.filename.endswith(".phh"):
        yield _single(item.filename, data)
        return
    code = item.filename.split("/")[2].split("-")[0]
    if code not in ROOMS:
        raise ValueError(f"Unknown room in {item.filename}")
    # One numeric TOML table per hand. Never silently concatenate sections.
    records = data.strip().split(b"\n\n")
    if len(records) != data.count(b"\n[") + 1:
        raise ValueError(f"Unexpected section boundaries in {item.filename}")
    for record in records:
        actions = _ACTIONS.search(record)
        number = _HAND.search(record)
        if not actions or b"\nvariant = 'NT'\n" not in record:
            yield None
            continue
        actions = actions[1]
        seats = actions.count(b"'d dh ")
        if not 2 <= seats <= 10:
            yield None
            continue
        # Some exports omit hand = ... . Ignore the file-local TOML section
        # number when identifying otherwise identical unnumbered hands.
        key = (
            number[1].decode()
            if number
            else "anon-" + hashlib.sha256(record.partition(b"\n")[2]).hexdigest()
        )
        yield (
            code.lower() + "-" + key,
            code,
            "NT",
            seats,
            actions.count(b" cbr "),
            int(b" sm" in actions),
            b"".join(_BOARD.findall(actions)).decode(),
        )


def _open_index(index, version):
    db = duckdb.connect(str(index), config={"memory_limit": "480MB", "threads": "2"})
    db.execute("SET enable_progress_bar = false")
    db.execute(
        "CREATE TABLE IF NOT EXISTS progress(version VARCHAR, position INTEGER, rejected BIGINT, seconds DOUBLE, duplicates BIGINT)"
    )
    db.execute(f"CREATE TABLE IF NOT EXISTS hands({_COLUMNS})")
    row = db.execute("SELECT version FROM progress").fetchone()
    if row is None:
        db.execute("INSERT INTO progress VALUES (?,0,0,0,NULL)", [version])
    elif row[0] != version:
        db.close()
        raise ValueError("Different PHH snapshot. Use a separate index path.")
    return db


def _stream(db, archive, workdir, batch_size=200_000):
    start, rejected = db.execute("SELECT position,rejected FROM progress").fetchone()
    items = archive.infolist()
    while start < len(items):
        started = time.perf_counter()
        rows = 0
        batch = Path(workdir) / "batch.csv"
        with batch.open("w", encoding="utf8", newline="") as out:
            writer = csv.writer(out, lineterminator="\n")
            while start < len(items) and rows < batch_size:
                item = items[start]
                if item.filename.endswith((".phh", ".phhs")):
                    if item.file_size > 2_000_000:
                        raise ValueError(f"Unexpected member size: {item.filename}")
                    for section, row in enumerate(_member_rows(item, archive.read(item))):
                        if row is None:
                            rejected += 1
                            continue
                        writer.writerow((row[0], start, section, *row[1:]))
                        rows += 1
                start += 1
        # A crash either commits both the data and cursor, or neither.
        db.begin()
        if rows:
            db.execute("COPY hands FROM ? (FORMAT CSV, HEADER FALSE, DELIMITER ',')", [str(batch)])
        db.execute(
            "UPDATE progress SET position=?, rejected=?, seconds=seconds+?",
            [start, rejected, time.perf_counter() - started],
        )
        db.commit()
        print(
            f"Checkpoint {start}/{len(items)} members (+{rows:,} hands, {rejected:,} rejected)",
            flush=True,
        )


def _summarize(db, size):
    version, _, rejected, seconds, duplicates = db.execute("SELECT * FROM progress").fetchone()
    if duplicates is None:
        started = time.perf_counter()
        db.begin()
        # Some room-specific hand numbers overlap. The key includes its namespace.
        db.execute("""
            CREATE TEMP TABLE collisions AS
            SELECT id, min(row(member, section)) AS first_seen
            FROM hands GROUP BY id HAVING count(*) > 1
        """)
        # Equal source IDs may describe different plays. Keep every occurrence
        # in the same transaction as the split into canonical and repeated rows.
        db.execute("""
            CREATE OR REPLACE TABLE repeated AS
            SELECT h.* FROM hands h JOIN collisions c ON h.id = c.id
            WHERE row(h.member, h.section) <> c.first_seen
        """)
        removed = db.execute("""
            DELETE FROM hands USING collisions
            WHERE hands.id = collisions.id
              AND row(hands.member, hands.section) <> collisions.first_seen
        """).fetchone()
        duplicates = removed[0]
        db.execute("""
            CREATE OR REPLACE VIEW occurrences AS
            SELECT id AS source_id, * FROM hands
            UNION ALL
            SELECT id AS source_id, * REPLACE (
                id || '-at-' || member || '-' || section AS id
            ) FROM repeated
        """)
        seconds += time.perf_counter() - started
        db.execute("UPDATE progress SET seconds=?, duplicates=?", [seconds, duplicates])
        db.commit()
    retained, collisions = db.execute("SELECT count(*), count(DISTINCT id) FROM repeated").fetchone()
    if retained != duplicates:
        raise ValueError("Missing repeated hand occurrences")
    by_room = {
        ROOMS[r]: n
        for r, n in db.execute("SELECT room,count(*) FROM hands GROUP BY room ORDER BY room").fetchall()
    }
    unique = sum(by_room.values())
    fallback = db.execute("SELECT count(*) FROM hands WHERE contains(id, '-anon-')").fetchone()[0]
    return {
        "version": version,
        "rows": unique + duplicates + rejected,
        "unique": unique,
        "duplicates": duplicates,
        "collision_keys": collisions,
        "rejected": rejected,
        "without_source_id": fallback,
        "bytes": size,
        "by_room": by_room,
        "seconds": round(seconds, 3),
        "processed_at": datetime.now(UTC).isoformat(),
    }


def ingest(archive: Path, index: Path, web: Path):
    archive, index = Path(archive), Path(index)
    with archive.open("rb") as raw:
        checksum = hashlib.file_digest(raw, "sha256").hexdigest()
    if checksum not in SNAPSHOTS:
        raise ValueError("Unrecognized PHH ZIP or incomplete download. Check the Zenodo checksum.")
    version, expected, md5 = SNAPSHOTS[checksum]
    index.parent.mkdir(parents=True, exist_ok=True)
    with (
        _open_index(index, version) as db,
        zipfile.ZipFile(archive) as z,
        TemporaryDirectory(dir=index.parent) as workdir,
    ):
        _stream(db, z, workdir)
        stats = _summarize(db, archive.stat().st_size)
        stats["empty_members"] = sum(
            i.filename.endswith(".phhs") and not i.file_size for i in z.infolist()
        )
    # Zenodo reports distinct source keys. V2 contains additional occurrences.
    source_rows = expected + (400 if version == "v2" else 0)
    if stats["unique"] != expected or stats["rows"] != source_rows or stats["rejected"]:
        raise ValueError(f"Expected {source_rows:,} records and {expected:,} unique hands, got {stats}")
    hands = _wsop_replays(archive)
    if len(hands) != 83:
        raise ValueError("Incomplete televised hand set")
    with duckdb.connect(str(index)) as db:
        db.begin()
        db.execute("CREATE OR REPLACE TABLE replays(id VARCHAR PRIMARY KEY, payload VARCHAR)")
        db.executemany(
            "INSERT INTO replays VALUES (?,?)",
            [(h["id"], json.dumps(h, ensure_ascii=False)) for h in hands],
        )
        db.commit()
    stats["replays"] = len(hands)
    stats["md5"] = md5
    stats["sha256"] = checksum
    _publish(web, version, stats, hands)
    return stats


def _filters(query):
    """Recognize explicit IDs, room names, variants, board cards and hand stages."""
    q = query.casefold()
    if match := re.search(r"\b(?:abs|ftp|ipn|ong|ps|pty|wsop|pluribus|example)-[a-z0-9-]+\b", q):
        prefix = match[0].split("-", 1)[0]
        room = prefix.upper() if prefix.upper() in ROOMS else prefix
        key = "id" if "-at-" in match[0] else "source_id"
        return ["room = ?", f"lower({key}) = ?"], [room, match[0]]
    where, args = [], []
    number = re.search(r"(?:hand|раздач[аиу]|wsop)\s*[№#]?\s*(\d{1,2})\b", q)
    if number and "wsop" in q:
        return ["room = 'wsop'", "id = ?"], [f"wsop-{int(number[1])}"]
    if number := re.search(r"\b\d{7,16}\b", q):
        where.append("ends_with(source_id, ?)")
        args.append("-" + number[0])
    rooms = [code for code, room in ROOMS.items() if room.casefold() in q]
    if "wsop" in q:
        rooms.append("wsop")
    if rooms:
        where.append("room IN (SELECT unnest(?))")
        args.append(rooms)
    if "rast" in q or "раст" in q:
        where.append("room = 'wsop'")
        where.append("id IN (SELECT id FROM replays WHERE contains(payload, 'Brian Rast'))")
    if ("wsop" in q or "rast" in q or "раст" in q) and re.search(
        r"\b(last|final(?! table)|последн|финальн)", q
    ):
        where.append(
            "id = (SELECT id FROM replays ORDER BY CAST(substr(id,6) AS INTEGER) DESC LIMIT 1)"
        )
    for word, variants in (
        ("razz", ["FR"]),
        ("разз", ["FR"]),
        ("omaha", ["PO", "FO/8"]),
        ("hold", ["NT", "FT"]),
        ("stud", ["F7S", "F7S/8"]),
    ):
        if word in q:
            where.append("variant IN (SELECT unnest(?))")
            args.append(variants)
            break
    if "showdown" in q or "вскрыти" in q:
        where.append("showdown")
    for street, size in (("river", 10), ("ривер", 10), ("turn", 8), ("flop", 6)):
        if re.search(r"\b" + street + r"\b", q):
            where.append("length(board) >= ?")
            args.append(size)
            break
    for card in re.findall(r"\b[2-9tjqka][shdc]\b", q):
        # The API casefolds queries. Avoid treating the common word "as" as a
        # board filter unless there is poker context or a standalone card.
        if (
            card == "as"
            and q != card
            and not rooms
            and not re.search(r"\b(board|river|flop|turn|showdown)\b", q)
        ):
            continue
        where.append("contains(board, ?)")
        args.append(card.capitalize())
    return where, args


def search(index: Path, query: str, limit: int = 10) -> list[dict]:
    """Look up source-backed evidence. Unknown terms alone never return arbitrary hands."""
    where, args = _filters(query)
    if not where or limit <= 0:
        return []
    with duckdb.connect(str(index), read_only=True) as db:
        version = db.execute("SELECT version FROM progress WHERE duplicates IS NOT NULL").fetchone()
        if version is None:
            raise ValueError("Poker import still in progress")
        sql = (
            "SELECT id,room,variant,seats,raises,showdown,board FROM occurrences WHERE "
            + " AND ".join(where)
        )
        if "wsop" in query.casefold() or "rast" in query.casefold() or "раст" in query.casefold():
            sql += " ORDER BY try_cast(substr(id, 6) AS INTEGER) DESC"
        elif any("source_id" in term for term in where):
            sql += " ORDER BY member,section"
        rows = db.execute(sql + " LIMIT ?", [*args, min(limit, 100)]).fetchall()
        found = []
        for key, room, variant, seats, raises, showdown, board in rows:
            title = f"{ROOMS[room]} · {key}"
            text = (
                f"{VARIANTS.get(variant, variant)}. {seats} players. "
                f"Bets and raises: {raises}. Showdown: {'yes' if showdown else 'no'}."
            )
            if board:
                text += " Board: " + " ".join(re.findall("..", board)) + "."
            if room == "wsop":
                h = json.loads(
                    db.execute("SELECT payload FROM replays WHERE id=?", [key]).fetchone()[0]
                )
                text += f" Winner: {h['winner']}. Pot: {h['pot']:,} chips."
                text += " Players: " + ", ".join(h["players"]) + "."
                if h["winning_low"]:
                    low = sorted(
                        h["winning_low"], key=lambda card: "A23456789TJQK".index(card[0]), reverse=True
                    )
                    text += " Winning low: " + " ".join(low) + "."
            found.append({"id": key, "title": title, "text": text, "source": SOURCE[version[0]]})
        return found


def replay(index: Path, archive: Path, hand_id: str) -> dict:
    """Retrieve a verified event frame set or reconstruct one archived hand on demand."""
    with duckdb.connect(str(index), read_only=True) as db:
        cached = db.execute("SELECT payload FROM replays WHERE id=?", [hand_id]).fetchone()
        if cached:
            return json.loads(cached[0])
        row = db.execute("SELECT member,section,room FROM occurrences WHERE id=?", [hand_id]).fetchone()
    if not row:
        raise KeyError(hand_id)
    member, section, room = row
    with zipfile.ZipFile(archive) as z:
        if member >= len(z.infolist()):
            raise ValueError("Archive does not match the poker index")
        item = z.infolist()[member]
        if item.file_size > 2_000_000:
            raise ValueError("Unexpected member size")
        raw = z.read(item)
        records = list(_member_rows(item, raw))
        if (
            section >= len(records)
            or records[section] is None
            or records[section][0] != hand_id.partition("-at-")[0]
        ):
            raise ValueError("Archive does not match the poker index")
        if item.filename.endswith(".phhs"):
            raw = raw.strip().split(b"\n\n")[section].partition(b"\n")[2]
            raw = re.sub(rb"\ntime_zone_abbreviation = [^\n]+", b"", raw)
    return _render(raw, hand_id, ROOMS[room])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--index", type=Path, required=True)
    parser.add_argument("--web", type=Path, default=Path("web/data/poker.json"))
    args = parser.parse_args()
    print(json.dumps(ingest(args.archive, args.index, args.web), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
