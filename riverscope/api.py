"""Local-only search, replay and grounded answers. No network dependency at startup."""

import json
import os
import re
from contextlib import contextmanager
from pathlib import Path
from threading import BoundedSemaphore
from typing import Literal
from urllib.parse import urlsplit

import duckdb
import httpx
import psycopg
from fastapi import FastAPI, HTTPException, Query
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import cs2, ledger, poker

WEB = Path(__file__).resolve().parents[1] / "web"
DATA = Path(os.getenv("RIVERSCOPE_DATA", "data"))
INDEX = Path(os.getenv("POKER_INDEX", DATA / "poker.duckdb"))
ARCHIVE = Path(os.getenv("POKER_ARCHIVE", DATA / "phh-v2.zip"))
MAX_READERS = BoundedSemaphore(2)
app = FastAPI(title="RiverScope", version="1.0")
app.add_middleware(
    TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver", "[::1]"]
)
Domain = Literal["all", "poker", "cs2", "casino"]


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    question: str = Field(min_length=2, max_length=180)


@contextmanager
def reader():
    if not MAX_READERS.acquire(blocking=False):
        raise HTTPException(503, "Archive is busy")
    try:
        yield
    except (OSError, duckdb.Error, ValueError) as exc:
        raise HTTPException(503, "Archive not ready. Check the import status.") from exc
    finally:
        MAX_READERS.release()


def export(name):
    return json.loads((WEB / "data" / (name + ".json")).read_bytes())


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "poker_index": INDEX.is_file(),
        "cs2_index": (DATA / "cs2/index.parquet").is_file(),
        "model_configured": bool(os.getenv("LOCAL_LLM_URL")),
    }


@app.get("/api/ledger")
def counts():
    dsn = os.getenv("DATABASE_URL")
    if not dsn:
        raise HTTPException(503, "PostgreSQL ledger not configured")
    try:
        return ledger.summary(dsn)
    except psycopg.Error as exc:
        raise HTTPException(503, "Ledger unavailable") from exc


@app.get("/api/hands/{hand_id}")
def hand(hand_id: str):
    if not re.fullmatch(r"[a-zA-Z0-9-]{1,100}", hand_id):
        raise HTTPException(400, "Invalid hand id")
    with reader():
        for row in export("poker")["hands"]:
            if row["id"] == hand_id:
                return row
        if INDEX.is_file() and ARCHIVE.is_file():
            try:
                return poker.replay(INDEX, ARCHIVE, hand_id)
            except KeyError:
                pass
    raise HTTPException(404, "Hand missing from the local archive")


def round_terms(q):
    q = q.casefold().replace("мираж", "mirage").replace("один против троих", "1v3")
    return re.sub(r"\b1\s*(?:против|vs?\.?)\s*([1-5])\b", r"1v\1", q)


@app.get("/api/rounds")
def rounds(
    q: str = Query("Mirage 1v3", min_length=1, max_length=100), limit: int = Query(4, ge=1, le=10)
):
    q = round_terms(q)
    with reader():
        if (DATA / "cs2/index.parquet").exists():
            return cs2.search_rounds(DATA / "cs2", q, limit)
        return preview_rounds(q, limit)


def preview_rounds(q, limit):
    key = re.sub(r"\b1v3\b", "", q).strip()
    return [x for x in export("cs2")["examples"] if key in ("", x["map"].lower(), x["id"])][:limit]


def hand_docs(q, limit):
    data = export("poker")
    # A room or player's name must never substitute for an absent tournament hand.
    number = re.search(r"\b(?:hand|раздач[аиу]|wsop)\s*[№#-]?\s*(?!2023\b)(\d{1,6})\b", q)
    if number:
        q = f"wsop-{int(number[1])}"
    if INDEX.is_file():
        rows = poker.search(INDEX, q, limit)
        if rows:
            return rows
    tokens = set(re.findall(r"[\w-]+", q))
    matches = []
    for h in data["hands"]:
        # The compact export can still answer questions when no bulk index is mounted.
        terms = set(
            re.findall(
                r"[\w-]+", f"{h['title']} {h['variant']} {h['id']} {' '.join(h['players'])}".lower()
            )
        )
        if not (terms & tokens or "раст" in q and "rast" in terms):
            continue
        text = f"{h['variant']}. Winner: {h['winner']}. Pot: {h['pot']:,} chips."
        if h.get("winning_low"):
            text += " Winning low: " + " ".join(h["winning_low"]) + "."
        score = len(tokens & terms)
        matches.append(
            (score, {"id": h["id"], "title": h["title"], "text": text, "source": data["source"]})
        )
    return [d for _, d in sorted(matches, key=lambda item: -item[0])[:limit]]


def search_reports(q, limit):
    period = re.search(r"\b20\d\d(?:-\d\d)?\b", q)
    results = []
    for row in export("casino")["months"]:
        if period and not row["month"].startswith(period[0]):
            continue
        summary = " · ".join(f"{key}: ${row[key]:,.2f}" for key in ("slots", "table", "poker", "total"))
        results.append(
            {
                "id": row["month"],
                "title": f"Pennsylvania · {row['month']}",
                "text": summary,
                "source": row["xlsx"],
            }
        )
    return results[:limit]


@app.get("/api/search")
def search(
    q: str = Query(min_length=2, max_length=180),
    domain: Domain = "all",
    limit: int = Query(5, ge=1, le=20),
):
    q = round_terms(q.strip())
    if len(q) < 2:
        raise HTTPException(422, "Please enter a longer query")
    with reader():
        if (
            domain == "casino"
            or domain == "all"
            and re.search(r"casino|pgcb|pennsylvania|slots|revenue|казино|слот|выручк|20\d\d-\d\d", q)
        ):
            return search_reports(q, limit)
        maps = export("cs2")["maps"]
        which = next((m for m in maps if m["name"].lower() in q), None)
        if domain == "cs2" or domain == "all" and (which or re.search(r"cs2|1\s*(?:v|против)", q)):
            query = q.replace("cs2", "").strip() or "1v3"
            directory = DATA / "cs2"
            if (directory / "index.parquet").exists():
                items = cs2.search_rounds(directory, query, min(limit, 5))
            else:
                items = preview_rounds(query, min(limit, 5))
            docs = []
            for r in items:
                state = r["frames"][r["start"]]
                docs.append(
                    {
                        "id": r["id"],
                        "title": f"{r['map']} · Match {r['match']} · Round {r['round']}",
                        "text": f"{state['s']}s: CT {len(state['ct'])} vs T {len(state['t'])}. Winner: {r['winner']}. Reason: {r['reason']}.",
                        "source": cs2.SOURCE,
                    }
                )
            return docs
        return hand_docs(q, limit)


def generate(question, doc):
    # Never use a public inference endpoint or credentials. The model runs on the host or Compose network.
    url = os.getenv("LOCAL_LLM_URL", "")
    endpoint = urlsplit(url)
    if (
        endpoint.scheme != "http"
        or endpoint.hostname not in {"127.0.0.1", "localhost", "llm", "host.docker.internal"}
        or endpoint.username
    ):
        return None
    # Small models can invent actions even when they quote the right numbers.
    # Constrain generation to a selection of exact, local evidence spans.
    spans = [s.strip() for s in re.split(r"(?<=\.) | · ", doc["text"]) if s.strip()]
    schema = {
        "type": "object",
        "properties": {
            "evidence": {
                "type": "array",
                "minItems": 1,
                "maxItems": len(spans),
                "items": {"type": "integer", "enum": list(range(len(spans)))},
            }
        },
        "required": ["evidence"],
        "additionalProperties": False,
    }
    prompt = "\n".join(f"{i} {value}" for i, value in enumerate(spans))
    request = {
        "model": os.getenv("LOCAL_LLM_MODEL", "local"),
        "temperature": 0,
        "max_tokens": 90,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "citations", "strict": True, "schema": schema},
        },
        "messages": [
            {
                "role": "system",
                "content": "Return evidence indices answering the question. Include winner, pot and winning low for showdown questions. Choose all relevant facts.",
            },
            {"role": "user", "content": f"Record: {doc['title']}\n{prompt}\nQuestion: {question}"},
        ],
    }
    try:
        with httpx.Client(trust_env=False, timeout=30) as client:
            res = client.post(url.rstrip("/") + "/chat/completions", json=request)
            res.raise_for_status()
            answer = json.loads(res.json()["choices"][0]["message"]["content"])["evidence"]
            if (
                not isinstance(answer, list)
                or not answer
                or not all(type(n) is int and 0 <= n < len(spans) for n in answer)
            ):
                return None
            keep = set(answer)
            if any(t in question.casefold() for t in ("how", "как", "won", "win", "побед", "выигр")):
                keep.update(
                    i
                    for i, s in enumerate(spans)
                    if s.startswith(("Winner:", "Winning low:", "Pot:", "Reason:"))
                )
            return " ".join(s for i, s in enumerate(spans) if i in keep)
    except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError, AttributeError):
        return None


@app.post("/api/ask")
def ask(body: Question):
    docs = search(body.question, "all", 3)
    if not docs:
        return {
            "mode": "no evidence",
            "answer": "No matching record in the local archive.",
            "sources": [],
        }
    doc = docs[0]
    text = generate(body.question, doc)
    return {
        "mode": "local model · extractive" if text else "retrieved record",
        "answer": text or doc["text"],
        "sources": [doc],
    }


app.mount("/", StaticFiles(directory=WEB, html=True), name="explorer")
