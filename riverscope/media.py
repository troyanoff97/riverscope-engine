"""Verify two Wikimedia Commons originals and Kenney's CC0 sound effects."""

import argparse
import hashlib
import json
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from zipfile import ZipFile

from PIL import Image, ImageSequence

SOURCES = {
    "Riffle_shuffle.gif": (
        "Casint",
        "https://commons.wikimedia.org/wiki/File:Riffle_shuffle.gif",
        "https://upload.wikimedia.org/wikipedia/commons/c/c4/Riffle_shuffle.gif",
        "d553263caa24bc620c063f4f3aa28128b993a6d083571c279f42870cbba102df",
    ),
    "Pile_of_Poker_Chips.jpg": (
        "Julian Lupyan",
        "https://commons.wikimedia.org/wiki/File:Pile_of_Poker_Chips.jpg",
        "https://upload.wikimedia.org/wikipedia/commons/0/0c/Pile_of_Poker_Chips.jpg",
        "6cdf990d1c9a52be58e1e208699d1072809d0b8d015357bb2196469bafb61575",
    ),
    "casino-audio.zip": (
        "Kenney Vleugels",
        "https://kenney.nl/assets/casino-audio",
        "https://opengameart.org/sites/default/files/kenney_casino-audio.zip",
        "f36250766ac5bc378c13708ddf12a23a8e54a3251f8d482c7536e51b5dbafa18",
    ),
}


def inspect_media(path):
    if path.suffix == ".zip":
        hashes = []
        with ZipFile(path) as archive:
            for item in archive.infolist():
                if item.filename.startswith("Audio/") and item.filename.endswith(".ogg"):
                    data = archive.read(item)
                    if not data.startswith(b"OggS") or b"\x01vorbis" not in data[:64]:
                        raise ValueError(f"Invalid Vorbis header in {item.filename}")
                    hashes.append(hashlib.sha256(data).hexdigest())
        if not hashes:
            raise ValueError("Missing audio files")
        return {"mime": "audio/ogg", "count": len(hashes)}, hashes

    fmt = {".gif": "GIF", ".jpg": "JPEG"}[path.suffix]
    with Image.open(path, formats=[fmt]) as image:
        frames = 0
        for frame in ImageSequence.Iterator(image):
            frame.load()
            frames += 1
        width, height = image.size
    return {
        "mime": Image.MIME[fmt],
        "count": 1,
        "width": width,
        "height": height,
        "frames": frames,
    }, []


def collect(cache, collector, offline):
    if not offline:
        for name, (_, _, url, digest) in SOURCES.items():
            source = "kenney" if name.endswith(".zip") else "wikimedia"
            subprocess.run(
                [
                    collector,
                    "fetch",
                    "-source",
                    source,
                    "-url",
                    url,
                    "-out",
                    str(cache / name),
                    "-sha256",
                    digest,
                ],
                check=True,
            )
    start = time.perf_counter()
    files, hashes = [], []
    for name, (author, page, url, digest) in SOURCES.items():
        path = cache / name
        manifest = json.loads(Path(f"{path}.json").read_text())
        with path.open("rb") as file:
            actual = hashlib.file_digest(file, "sha256").hexdigest()
        if (
            actual != digest
            or manifest["sha256"] != digest
            or manifest["url"] != url
            or path.stat().st_size != manifest["bytes"]
        ):
            raise ValueError(f"Invalid media cache for {name}")
        metadata, tracks = inspect_media(path)
        hashes.extend(tracks or [actual])
        files.append(
            {
                "name": name,
                "author": author,
                "url": page,
                "license": "CC0 1.0",
                "license_url": "https://creativecommons.org/publicdomain/zero/1.0/",
                "bytes": manifest["bytes"],
                "sha256": digest,
                **metadata,
            }
        )
    return {
        "files": files,
        "stats": {
            "rows": len(hashes),
            "unique": len(set(hashes)),
            "duplicates": len(hashes) - len(set(hashes)),
            "rejected": 0,
            "bytes": sum(item["bytes"] for item in files),
            "seconds": round(time.perf_counter() - start, 3),
            "processed_at": datetime.now(UTC).isoformat(),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--collector", default="collector")
    parser.add_argument("--cache", type=Path, default=Path("data/media"))
    parser.add_argument("--offline", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("web/data/media.json"))
    args = parser.parse_args()
    result = collect(args.cache, args.collector, args.offline)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    temp = args.output.with_suffix(".tmp")
    temp.write_text(json.dumps(result, separators=(",", ":")) + "\n")
    temp.replace(args.output)
    print(json.dumps(result["stats"]))


if __name__ == "__main__":
    main()
