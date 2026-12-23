import hashlib
import json
from zipfile import ZipFile

import pytest

from riverscope import media


def test_verify_local_media_and_reject_modified_file(tmp_path, monkeypatch):
    # A one-pixel GIF89a fixture, independent of the online corpus.
    path = tmp_path / "fixture.gif"
    data = bytes.fromhex("47494638396101000100800000000000ffffff2c00000000010001000002024401003b")
    digest = hashlib.sha256(data).hexdigest()
    path.write_bytes(data)
    manifest = {"bytes": len(data), "sha256": digest, "url": "https://example.org/fixture.gif"}
    (tmp_path / "fixture.gif.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(media, "SOURCES", {path.name: ("test", "source", manifest["url"], digest)})
    result = media.collect(tmp_path, None, True)
    item = result["files"][0]
    assert (item["mime"], item["width"], item["height"], item["frames"]) == ("image/gif", 1, 1, 1)
    path.write_bytes(data[:-1] + b"!")
    with pytest.raises(ValueError, match="Invalid media cache"):
        media.collect(tmp_path, None, True)


def test_audio_counts_members_excluding_preview(tmp_path):
    path = tmp_path / "sounds.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr("Preview.ogg", b"unused")
        archive.writestr("Audio/a.ogg", b"OggS\x01vorbis")
        archive.writestr("Audio/b.ogg", b"OggS\x01vorbis")
    info, hashes = media.inspect_media(path)
    assert info == {"mime": "audio/ogg", "count": 2}
    assert len(set(hashes)) == 1
    with ZipFile(path, "a") as archive:
        archive.writestr("Audio/c.ogg", b"broken")
    with pytest.raises(ValueError, match="Invalid Vorbis"):
        media.inspect_media(path)
