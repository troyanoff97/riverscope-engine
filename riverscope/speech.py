"""Read-only, recording-scoped retrieval over the published speech archive."""

import json
import re
import sqlite3
from functools import lru_cache
from typing import Literal, get_args

from . import inference, streams

Recording = Literal["godot", "casino", "wpt"]
ADULT = {"casino", "wpt"}

_QUESTION_WORDS = """
расскажи рассказывает говорили сказано сообщает упоминается говорил упомянул спикер спикера автор
лектор докладчик презентации докладе записи каком этот это чем зачем почему сколько
какая каких какие какую где кто проблема проблемы возникли может быть можно ли как называется
здесь фраза фразу между разницу разница нужен нужна нужно были был было упомянули говорится расскажет расскажите возникает возникла
его ему ее там том для на про the can could he she say mention about talks does speaker discuss
tell us was were have many how talk problems occurred happens happen happened explain mentions kind difference between phrase question did their when why there they does mentioned
"""
STOP = streams.FILLER | set(_QUESTION_WORDS.split())


def tokens(text):
    text = text.casefold().replace("ё", "е").replace("c++", "cpp").replace("с++", "cpp")
    return re.findall(r"[^\W_]+", text)


def terms(question):
    # FTS prefixes cover common Russian cases without a morphological model on Render.
    words = []
    for word in tokens(question):
        if word in STOP or len(word) < 2:
            continue
        if len(word) > 4:
            word = re.sub(r"(ами|ями|ого|ому|ах|ях|ов|ей|ам|ом|ы|а|е|и|у|я|ь)$", "", word)
        if len(word) >= 5 and word.isascii() and word.endswith("s") and not word.endswith("ss"):
            word = word[:-1]
        words.append(word)
    return list(dict.fromkeys(words))


@lru_cache(maxsize=len(get_args(Recording)))
def index(root, recording):
    data = json.loads((root / "speech" / f"{recording}.json").read_text(encoding="utf-8"))
    if data["id"] != recording:
        raise ValueError("Mismatched recording")
    db = sqlite3.connect(":memory:", check_same_thread=False)
    db.execute("CREATE VIRTUAL TABLE words USING fts5(sentence)")
    db.executemany(
        "INSERT INTO words(rowid, sentence) VALUES (?,?)",
        (
            (i, " ".join(tokens(row["text"] + " " + row.get("translation", ""))))
            for i, row in enumerate(data["segments"], 1)
        ),
    )
    db.commit()
    return data, db


def search(root, recording, question, mature):
    if recording not in get_args(Recording) or (recording in ADULT and not mature):
        return []
    keys = terms(question)
    if recording == "wpt":
        # A completed action differs from a commentator considering a possible fold.
        filler = {"случилос", "произошло", "комментатор", "была", "сделал", "hit"}
        aliases = {"иэна": "иэн", "фишек": "фиш", "королей": "корол"}
        if {"когда", "when"}.intersection(tokens(question)):
            aliases.update({"fold": "folded", "фолд": "сбросил"})
        keys = list(dict.fromkeys(aliases.get(t, t) for t in keys if t not in filler))
    if not keys:
        return []
    data, db = index(root, recording)
    clauses = [f'"{word}"*' for word in keys]
    rows = db.execute(
        "SELECT rowid FROM words WHERE words MATCH ? ORDER BY rank, rowid LIMIT 12",
        (" OR ".join(clauses),),
    )
    results = []
    for (i,) in rows:
        row = data["segments"][i - 1]
        results.append(
            {
                **row,
                "id": f"speech-{recording}-{i}",
                "kind": "caption",
                "provider": "youtube",
                "title": data["title"],
                "channel": data["channel"],
                "author": data["author"],
                "source": data["source"] + f"&t={int(row['start_seconds'])}s",
            }
        )
    count = re.search(r"\b(?:сколько|how many|how much)\s+(.+)", question, re.IGNORECASE)
    if count and (subjects := terms(count[1])):
        # Prefer quantities attached to the noun being counted over unrelated numbers.
        number = (
            r"(?:\d+|one|two|three|four|five|six|seven|eight|nine|ten|один|два|две|три|четыре|пять)"
        )
        pattern = re.compile(rf"\b{number}\s+{re.escape(subjects[0])}", re.IGNORECASE)
        exact = [d for d in results if pattern.search(d["text"] + " " + d.get("translation", ""))]
        if exact:
            return exact[:3]

    # BM25 ranks even a single coincidental word. For multi-term questions
    # require a majority in the same passage and retain the best coverage.
    def coverage(doc):
        words = tokens(doc["text"] + " " + doc.get("translation", ""))
        return sum(any(w.startswith(key) for w in words) for key in keys)

    scores = [coverage(doc) for doc in results]
    best = max(scores, default=0)
    if best * 2 <= len(keys):
        return []
    return [doc for doc, score in zip(results, scores, strict=True) if score == best][:3]


def answer(body, docs):
    spans = [d.get("translation") or d["text"] if body.locale == "ru" else d["text"] for d in docs]
    choices = inference.select_evidence(
        body.question,
        [s[:230] for s in spans],
        "Select only the speech passages that best answer the question. Prefer a direct answer.",
    )
    keep = sorted(choices) if choices else range(len(docs))
    return {
        "mode": "hosted model · extractive" if choices else "retrieved record",
        "answer": "\n".join(f"[{n}] {docs[i]['author']} · {spans[i]}" for n, i in enumerate(keep, 1)),
        "sources": [docs[i] for i in keep],
    }
