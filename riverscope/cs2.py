"""Index CS2RB snapshots and export observed clutch situations for the web viewer."""

import argparse
import hashlib
import json
import math
import re
import time
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path
from zipfile import ZipFile

import duckdb

ARCHIVE_SHA256 = "5b3cd59a9c3c2347470e3ab904b9f37fa98ee358a519d63c3158bdf6982f8fa7"
MAPS = ("Mirage", "Dust2", "Inferno", "Ancient", "Nuke", "Anubis", "Overpass")
FILES = {"de_" + name.lower(): name for name in MAPS}
SOURCE = "https://doi.org/10.5281/zenodo.22970589"


def sha256(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def extract(archive, directory):
    """Pin the release and reuse individual files only if they still verify."""
    if sha256(archive) != ARCHIVE_SHA256:
        raise ValueError("Expected the CS2RB v1.0 main archive from Zenodo")
    with ZipFile(archive) as z:
        checks = z.read("cs2rb_v1/SHA256SUMS.txt").decode()
        for line in checks.splitlines():
            digest, name = line.split()
            if Path(name).is_absolute() or ".." in Path(name).parts:
                raise ValueError(f"Invalid archive path {name}")
            dest = directory / name
            if dest.is_file() and sha256(dest) == digest:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            temp = dest.with_suffix(".part")
            with z.open(f"cs2rb_v1/{name}") as src, temp.open("wb") as output:
                h = hashlib.sha256()
                while block := src.read(1024 * 1024):
                    output.write(block)
                    h.update(block)
            if h.hexdigest() != digest:
                raise ValueError(f"Invalid checksum for {name}")
            temp.replace(dest)


def connect():
    return duckdb.connect(config={"threads": 1, "memory_limit": "384MB"})


def _state_file(directory, key):
    return str(directory / "states" / f"{key}.parquet")


def _index_map(db, directory, key, expected):
    path = _state_file(directory, key)
    # A situation can persist across several snapshots. Store the first matching tick per round.
    first = ", ".join(
        f"min(tick) FILTER (WHERE solo = 1 AND opponents = {n}) AS vs{n}" for n in range(1, 6)
    )
    db.execute(
        f"""
        CREATE OR REPLACE TEMP TABLE batch AS
        SELECT map_name, match_id, demo_id, round_num, label_ct, win_reason,
               count(*) AS samples, count(DISTINCT tick) AS unique_ticks,
               max(tick) AS last_tick, {first}
        FROM (
            SELECT *, IF(label_ct=1, ct_alive, t_alive) AS solo,
                      IF(label_ct=1, t_alive, ct_alive) AS opponents
            FROM read_parquet(?)
        )
        GROUP BY map_name, match_id, demo_id, round_num, label_ct, win_reason
    """,
        [path],
    )
    # Compare every round against independent metadata. Some recorded rounds have no
    # eligible observations, and therefore do not belong in the search index.
    mismatches = db.execute(
        """
        SELECT count(*) FROM batch
        FULL JOIN (SELECT * FROM read_parquet(?) WHERE map_name=? AND v1_states>0)
        USING (map_name, match_id, demo_id, round_num, label_ct, win_reason)
        WHERE samples IS DISTINCT FROM v1_states OR samples <> unique_ticks
    """,
        [str(directory / "rounds.parquet"), key],
    ).fetchone()[0]
    states, unique, rounds, matches, clutches = db.execute("""
        SELECT sum(samples), sum(unique_ticks), count(*), count(DISTINCT match_id), count(vs3) FROM batch
    """).fetchone()
    if mismatches or (states, rounds, matches) != (
        expected["states"],
        expected["rounds"],
        expected["matches"],
    ):
        raise ValueError(f"Unexpected counts, labels or repeated ticks in {key} ({mismatches} rounds)")
    # Position extrema across all ten anonymous slots produce one common scale per map.
    extrema = []
    for axis in ("x", "y"):
        cols = ", ".join(f"p{i}_{axis}" for i in range(10))
        extrema += [f"min(least({cols}))", f"max(greatest({cols}))"]
    bounds = db.execute(f"SELECT {', '.join(extrema)} FROM read_parquet(?)", [path]).fetchone()
    db.execute("INSERT INTO rounds SELECT * EXCLUDE (unique_ticks) FROM batch")
    return {
        "name": FILES[key],
        "states": states,
        "unique": unique,
        "rounds": rounds,
        "matches": matches,
        "clutches": clutches,
        "bounds": bounds,
    }


def index(db, directory):
    manifest = json.loads((directory / "dataset_manifest.json").read_text())
    db.execute("""
        CREATE TEMP TABLE rounds(
            map_name VARCHAR, match_id INTEGER, demo_id INTEGER, round_num INTEGER,
            label_ct BOOLEAN, win_reason VARCHAR, samples INTEGER, last_tick INTEGER,
            vs1 INTEGER, vs2 INTEGER, vs3 INTEGER, vs4 INTEGER, vs5 INTEGER
        )
    """)
    maps = [_index_map(db, directory, key, manifest["per_map"][key]) for key in FILES]
    counts = db.execute("""
        SELECT sum(samples), count(*), count(DISTINCT match_id), count(DISTINCT demo_id) FROM rounds
    """).fetchone()
    totals = manifest["totals"]
    if counts != tuple(totals[k] for k in ("states", "rounds", "matches", "recordings")):
        raise ValueError("CS2RB totals do not match the release manifest")
    temp = directory / "index.tmp"
    db.execute(
        "COPY (SELECT * FROM rounds ORDER BY map_name, demo_id, round_num) TO ? (FORMAT PARQUET)",
        [str(temp)],
    )
    bounds = {m["name"]: m.pop("bounds") for m in maps}
    metadata = directory / "bounds.tmp"
    metadata.write_text(json.dumps(bounds, allow_nan=False))
    metadata.replace(directory / "bounds.json")
    temp.replace(directory / "index.parquet")
    return {**totals, "maps": maps, "clutches": sum(m["clutches"] for m in maps)}


def _project(bounds, x, y):
    left, right, bottom, top = bounds
    scale = 90 / max(right - left, top - bottom)
    return [
        round(50 + (x - (left + right) / 2) * scale, 2),
        round(50 - (y - (bottom + top) / 2) * scale, 2),
    ]


def _examples(db, directory, selected, n):
    bounds = json.loads((directory / "bounds.json").read_text())
    sites = json.loads((directory / "geometry.json").read_text())["maps"]
    examples = {}
    for key, match, number, won_ct, reason, start in selected:
        side = "CT" if won_ct else "T"
        name = FILES[key]
        examples[key, match, number] = {
            "id": f"{name.lower()}-{match}-{number}" + ("" if n == 3 else f"-1v{n}"),
            "map": name,
            "match": match,
            "round": number,
            "side": side,
            "winner": side,
            "reason": reason,
            "sites": {k: _project(bounds[name], *v) for k, v in sites[key]["centers"].items()},
            "frames": [],
            "start_tick": start,
        }
    # A list of files avoids opening the six other maps for a one-map query.
    paths = sorted({_state_file(directory, key) for key, _, _ in examples})
    if not paths:
        return []
    db.execute("CREATE OR REPLACE TEMP TABLE selected(map_name VARCHAR, match_id INT, round_num INT)")
    db.executemany("INSERT INTO selected VALUES (?, ?, ?)", list(examples))
    players = ", ".join(f"p{i}_x, p{i}_y, p{i}_hp, p{i}_alive" for i in range(10))
    frames = db.execute(
        f"""
        SELECT map_name, match_id, round_num, tick, elapsed_s, planted, site_a, site_b, {players}
        FROM read_parquet(?) JOIN selected USING(map_name, match_id, round_num)
        ORDER BY map_name, match_id, round_num, tick
    """,
        [paths],
    ).fetchall()
    for (
        key,
        match,
        number,
        tick,
        elapsed,
        planted,
        site_a,
        site_b,
        *positions,
    ) in frames:
        entry = examples[key, match, number]
        if tick == entry["start_tick"]:
            entry["start"] = len(entry["frames"])
        bomb = ("A" if site_a else "B" if site_b else "?") if planted else None
        frame = {"s": int(elapsed), "ct": [], "t": [], "bomb": bomb}
        for i in range(10):
            x, y, hp, alive = positions[i * 4 : i * 4 + 4]
            if alive:
                point = _project(bounds[entry["map"]], x, y)
                frame["ct" if i < 5 else "t"].append([*point, round(hp * 100)])
        entry["frames"].append(frame)
    for entry in examples.values():
        del entry["start_tick"]
        if "start" not in entry:
            raise ValueError(f"Missing starting snapshot for {entry['id']}")
        current = entry["frames"][entry["start"]]
        winner = entry["winner"].lower()
        if len(current[winner]) != 1 or len(current["ct"]) + len(current["t"]) != n + 1:
            raise ValueError(f"Snapshot and alive counts disagree for {entry['id']}")
    return list(examples.values())


def _search(db, directory, query, limit):
    # A query may specify a map, observed player count or exact exported round ID.
    query = query.strip().lower().replace("de_", "").replace("dust 2", "dust2")
    ident = re.fullmatch(r"([a-z0-9]+)-(\d{1,8})-(\d{1,3})(?:-1v[1-5])?", query)
    vs = re.search(r"\b(\d+)\s*(?:vs?\.?|против|:)\s*(\d+)\b", query)
    if vs and (vs[1] != "1" or vs[2] not in ("1", "2", "3", "4", "5")):
        return []
    map_name = next((k for k in FILES if re.search(rf"\b{k[3:]}\b", query)), None)
    if query and not (map_name or vs):
        return []
    n = int(vs[2]) if vs else 3
    clauses = [f"vs{n} IS NOT NULL"]
    args = [str(directory / "index.parquet")]
    if map_name:
        clauses.append("map_name = ?")
        args.append(map_name)
    if ident:
        clauses.append("match_id = ? AND round_num = ?")
        args.extend((int(ident[2]), int(ident[3])))
    # Prefer examples that show each transition, and alternate the two winning sides.
    selected = db.execute(
        f"""
        SELECT map_name, match_id, round_num, label_ct, win_reason, vs{n}
        FROM read_parquet(?) WHERE {" AND ".join(clauses)}
        ORDER BY row_number() OVER (
            PARTITION BY label_ct ORDER BY
                (vs2 - vs3 BETWEEN 1 AND 640 AND vs1 - vs2 BETWEEN 1 AND 640) DESC NULLS LAST,
                (vs3 < vs2 AND vs2 < vs1) DESC NULLS LAST,
                last_tick - vs{n} DESC, demo_id, round_num
        ), label_ct, demo_id, round_num LIMIT ?
    """,
        [*args, limit],
    ).fetchall()
    return _examples(db, directory, selected, n)


def search_rounds(directory: Path | str, query: str, limit: int = 10) -> list[dict]:
    """Find rounds won by the side observed alone against N opponents (default 3)."""
    if not 1 <= limit <= 100:
        raise ValueError("limit must be between 1 and 100")
    with connect() as db:
        return _search(db, Path(directory), query, limit)


def _showcase(db, directory, name):
    """Keep two wins per side and prefer readable opening positions on small screens."""
    candidates = _search(db, directory, name, 40)

    def clearance(entry):
        start = entry["frames"][entry["start"]]
        pairs = combinations(start["ct"] + start["t"], 2)
        # Keep the transition ranking once markers fit without overlap.
        return min(11, min(math.dist(a[:2], b[:2]) for a, b in pairs))

    candidates.sort(key=clearance, reverse=True)
    for side in ("T", "CT"):
        yield from [row for row in candidates if row["side"] == side][:2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--directory", type=Path, default=Path("data/cs2"))
    parser.add_argument("--output", type=Path, default=Path("web/data/cs2.json"))
    args = parser.parse_args()
    start = time.perf_counter()
    extract(args.archive, args.directory)
    with connect() as db:
        counts = index(db, args.directory)
        examples = [ex for name in MAPS for ex in _showcase(db, args.directory, name)]
    unique = sum(m["unique"] for m in counts["maps"])
    stats = {
        "rows": counts["states"],
        "unique": unique,
        "duplicates": counts["states"] - unique,
        "rejected": 0,
        "bytes": args.archive.stat().st_size,
        "seconds": round(time.perf_counter() - start, 3),
        "processed_at": datetime.now(UTC).isoformat(),
    }
    result = {
        "source": "William Bishop · CS2RB v1.0",
        "url": SOURCE,
        "license": "CC BY 4.0",
        "license_url": "https://creativecommons.org/licenses/by/4.0/",
        "changes": "Selected snapshots with normalized positions, grouped by round and map.",
        "sha256": ARCHIVE_SHA256,
        **counts,
        "stats": stats,
        "examples": examples,
    }
    out = args.output
    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix(".tmp")
    temp.write_text(json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n")
    temp.replace(out)
    print(json.dumps({**counts, **stats, "examples": len(examples)}))


if __name__ == "__main__":
    main()
