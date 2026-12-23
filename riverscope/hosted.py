"""Loopback-only demo engine. Go owns the public listener and provider credentials."""

import logging
import os
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, model_validator

from . import inference, preview, radio, speech, streams, watch

EXPORTS = Path(__file__).resolve().parents[1] / "web" / "data"
MODEL = "Qwen2.5 0.5B"
transcript = radio.Transcript()
watcher = watch.Monitor()
PERIODS = {"kick": 300, "youtube": 300}
PAIRS = [(p, t) for p in PERIODS for t in ("cs2", "poker", "casino")]
locks = {pair: threading.Lock() for pair in PAIRS}
cycle_lock = threading.Lock()
last_cycle = None
logger = logging.getLogger("uvicorn.error")


class SpeechAccess(BaseModel):
    model_config = ConfigDict(extra="forbid")
    mature: bool = Field(strict=True)


class Question(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")
    question: str = Field(min_length=2, max_length=180)
    domain: Literal["all", "streams", "archive", "speech", "radio", "watch"] = "all"
    stream_id: str | None = Field(default=None, pattern=r"^[a-f0-9]{24}$")
    station: radio.Station | None = None
    recording: speech.Recording | None = None
    provider: streams.Provider | None = None
    topic: streams.Topic | None = None
    mature: bool = Field(default=False, strict=True)
    locale: Literal["ru", "en"] = "ru"

    @model_validator(mode="after")
    def check_scope(self):
        if (self.domain == "speech") != (self.recording is not None):
            raise ValueError("Choose a recording for speech questions only")
        if (self.domain == "radio") != (self.station is not None):
            raise ValueError("Choose a receiver for radio questions only")
        if (self.domain == "watch") != (self.stream_id is not None):
            raise ValueError("Choose a current stream for watch questions only")
        if (self.recording or self.station or self.stream_id) and (self.topic or self.provider):
            raise ValueError("Transcripts are scoped to a single source")
        return self


def update(pair, max_age, *, background=False):
    provider, topic = pair
    with locks[pair]:
        old = streams.current(*pair)
        if old and time.time() - old.stamp < max_age:
            return True
        try:
            selection = streams.Selection(provider=provider, topic=topic)
            streams.install(selection, streams.fetch(selection, background=background))
            return True
        except (httpx.HTTPError, ValueError, sqlite3.Error):
            logger.warning("Refresh unavailable for %s/%s", provider, topic)
            return False


def cycle(force=False):
    global last_cycle
    with cycle_lock:
        # The hourly job may have discovered broadcasts after a cold-start
        # channel sync. Re-read Go's coalesced snapshot on explicit refresh.
        with ThreadPoolExecutor(max_workers=4) as pool:
            tasks = [
                pool.submit(update, pair, 0 if force else PERIODS[pair[0]], background=True)
                for pair in PAIRS
            ]
            ok = [job.result() for job in tasks]
        if all(ok):
            last_cycle = datetime.now(UTC).isoformat()
        return ["/".join(pair) for pair, success in zip(PAIRS, ok, strict=True) if not success]


def collect(stop):
    while not stop.is_set():
        failed = cycle()
        stop.wait(60 if failed else 300)


@asynccontextmanager
async def lifespan(_):
    # Only the trusted container environment can select the Go port.
    port = int(os.getenv("PORT", "8080"))
    streams.COLLECTORS["local"] = f"http://127.0.0.1:{port}"
    stop = threading.Event()
    worker = threading.Thread(target=collect, args=(stop,), daemon=True)
    worker.start()
    if model := os.getenv("RIVERSCOPE_RADIO_MODEL"):
        threading.Thread(
            target=watcher.run, args=(stop, streams.COLLECTORS["local"], model), daemon=True
        ).start()
        threading.Thread(
            target=radio.listen,
            args=(stop, model, streams.COLLECTORS["local"], transcript),
            daemon=True,
        ).start()
    try:
        yield
    finally:
        stop.set()
        watcher.wake.set()
        watcher.changed.set()


app = FastAPI(lifespan=lifespan, openapi_url=None)


def ready():
    try:
        with httpx.Client(trust_env=False, timeout=2) as client:
            return client.get("http://127.0.0.1:18081/health").status_code == 200
    except httpx.HTTPError:
        return False


@app.get("/v1/radio")
def radio_feed():
    return transcript.snapshot()


@app.get("/v1/watch")
def status():
    return watcher.snapshot()


@app.post("/v1/watch/speech")
def live_speech(access: SpeechAccess):
    return watcher.speech(access.mature)


@app.get("/v1/index")
def index():
    return {
        "feeds": streams.status(),
        "model": MODEL,
        "ready": ready(),
        "last_cycle": last_cycle,
        "max_age_seconds": streams.TTL,
    }


@app.post("/v1/refresh")
def refresh():
    failed = cycle(force=True)
    watcher.wake.set()
    return {**index(), "failed": failed}


def broadcast_status(recording):
    # Use Go's current CC listing, never the date of a saved observation.
    data = watch.directory(streams.COLLECTORS["local"], "youtube", "casino", True)
    if not data or data.discovery_pending:
        return []
    for item in data.items:
        if not (
            item.live
            and item.license == watch.CC
            and item.url == recording["source"]
            and item.url.endswith("=" + item.broadcast_id)
            and item.channel_id == recording["channel_id"]
        ):
            continue
        try:
            start = watch.timestamp(item.started_at)
            if not 0 < start <= watch.timestamp(data.fetched_at):
                continue
        except (ValueError, OSError, OverflowError):
            continue
        utc = datetime.fromtimestamp(start, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
        return [
            {
                "id": "youtube-" + item.broadcast_id,
                "kind": "broadcast",
                "provider": "youtube",
                "channel": item.channel,
                "author": item.channel,
                "source": item.url,
                "title": item.title,
                "observed_at": data.fetched_at,
                "started_at": item.started_at,
                "text": f"YouTube reported this stream live at the last check. It started on {utc}.",
                "translation": f"При последней проверке YouTube подтвердил эфир. Начало трансляции {utc}.",
            }
        ]
    return []


def retrieve(body):
    q = body.question
    if body.domain == "watch":
        return watcher.search(body.stream_id, q) if body.mature else []
    if body.domain == "radio":
        return transcript.search(body.station, q)
    if body.domain == "speech":
        return speech.search(EXPORTS, body.recording, q, body.mature, live_lookup=broadcast_status)
    if body.domain == "archive" or (
        body.domain == "all" and not body.provider and not streams.stream_question(q)
    ):
        return preview.search(EXPORTS, q, body.locale)
    if body.topic == "casino" and not body.mature:
        return []
    if body.provider and body.topic:
        pair = body.provider, body.topic
        # A YouTube feed may have gained live results since background collection.
        # Go coalesces concurrent lookups and caches the verified response.
        if not update(pair, 90 if body.provider == "kick" else 0) and not streams.current(*pair):
            raise HTTPException(503, "Source unavailable")
    # This image includes no private recordings, database connections or archive mounts.
    found = streams.search(EXPORTS, q, 3, provider=body.provider, topic=body.topic, mature=body.mature)
    # Never present an old snapshot as a current broadcast during an outage.
    return [
        doc
        for doc in found
        if not doc.get("live")
        or time.time() - datetime.fromisoformat(doc["fetched_at"]).timestamp() <= 360
    ]


def answer(body, docs):
    if not docs:
        return {"mode": "no evidence", "answer": "", "sources": []}
    if body.domain in ("speech", "radio", "watch"):
        return speech.answer(body, docs)
    if "provider" in docs[0]:
        candidates = [d for d in docs if d["provider"] == docs[0]["provider"]]
        # Prefer a direct timestamp match over a channel footer with the same keyword.
        candidates = [d for d in candidates if d.get("kind") == "chapter"] or candidates
        generated = inference.compose_feed(body.question, candidates, body.locale)
        summary, selected = generated or ("", candidates)
        quotes = "\n".join(f"[{n}] {d['channel']} · {d['text']}" for n, d in enumerate(selected, 1))
        return {
            "mode": "hosted model · cited" if generated else "retrieved record",
            "summary": summary,
            "answer": (summary + "\n" if summary else "") + quotes,
            "sources": selected,
        }
    # Keep each complete record together so a winner cannot be paired with another pot.
    facts = [d["title"] + " — " + d["text"] for d in docs]
    selected = inference.select_evidence(body.question, facts, "Choose the relevant archive records.")
    choices = sorted(selected) if selected else range(len(docs))
    return {
        "mode": "hosted model · extractive" if selected else "retrieved record",
        "answer": "\n".join(f"[{i}] {facts[n]}" for i, n in enumerate(choices, 1)),
        "sources": [docs[n] for n in choices],
    }


@app.post("/v1/ask")
def ask(body: Question):
    start = time.monotonic()
    result = answer(body, retrieve(body))
    if (
        result["sources"]
        and result["sources"][0].get("kind") == "broadcast"
        and time.time() - watch.timestamp(result["sources"][0]["observed_at"]) >= watch.TTL
    ):
        result = answer(body, [])
    if body.domain == "watch" and result["sources"]:
        # Expiration or revocation can occur while the model is generating.
        valid = {cue["id"] for cue in watcher.speech(body.mature)["segments"]}
        if any(source["id"] not in valid for source in result["sources"]):
            result = answer(body, [])
    return {**result, "model": MODEL, "elapsed_ms": round((time.monotonic() - start) * 1000)}
