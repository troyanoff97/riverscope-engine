"""Add searchable Russian translations to English site transcripts during publication."""

import json
import tempfile
import urllib.request
from hashlib import file_digest
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZipFile

MODEL = "opus-mt-en-ru-ctranslate2-int8"
REVISION = "9ae164a637a7e380d3e09768899c886af9925afe"
URL = f"https://huggingface.co/ordois/{MODEL}/resolve/{REVISION}/{MODEL}.zip"
SHA = "f4c3ab9becb25549673ae407c5db73f86bcf57719426e497c592415a5b512bcd"


def translate(record, directory):
    import ctranslate2
    from sentencepiece import SentencePieceProcessor

    archive = directory / "mt.zip"
    if not archive.exists():
        with urllib.request.urlopen(URL, timeout=90) as source, archive.open("wb") as f:
            copyfileobj(source, f)
    with archive.open("rb") as f:
        if file_digest(f, "sha256").hexdigest() != SHA:
            raise ValueError("Unexpected translation model")
    with ZipFile(archive) as bundle:
        bundle.extractall(directory)
    model = directory / MODEL
    encode = SentencePieceProcessor(model_file=str(model / "source.spm"))
    decode = SentencePieceProcessor(model_file=str(model / "target.spm"))
    translator = ctranslate2.Translator(str(model), device="cpu", compute_type="int8", intra_threads=4)
    segments = record["segments"]
    tokens = encode.encode([row["text"] for row in segments], out_type=str)
    # Marian expects an explicit end-of-source token. Omitting it causes repetition.
    results = translator.translate_batch(
        [line + ["</s>"] for line in tokens],
        beam_size=3,
        max_batch_size=8,
        max_decoding_length=220,
        no_repeat_ngram_size=5,
    )
    for segment, result in zip(segments, results, strict=True):
        segment["translation"] = decode.decode(result.hypotheses[0]).strip()
    record["translation_model"] = MODEL
    record["translation_revision"] = REVISION


def main():
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("transcript", type=Path)
    args = parser.parse_args()
    record = json.loads(args.transcript.read_text(encoding="utf-8"))
    if record["language"] != "en":
        parser.error("Expected English speech")
    with tempfile.TemporaryDirectory() as directory:
        translate(record, Path(directory))
    tmp = args.transcript.with_suffix(".tmp")
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(args.transcript)


if __name__ == "__main__":
    main()
