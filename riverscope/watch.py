"""Discover live games through Go. Only the broadcaster's separate opt-in feed supplies audio."""

import hashlib
import http.client
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool

from . import podcast, publisher, radio, streams
from .podcast import timestamp

PAIRS = [(p, t) for p in ("youtube", "kick") for t in ("poker", "casino")]
TTL = 360
POLL = 90
CC = "creativeCommon"
PROOF = "/.well-known/riverscope.json"
MARKER = re.compile(
    r"(?:\[RiverScope:([a-z0-9.-]{3,253})\]|(?:^|\s)https://([a-z0-9.-]{3,253})"
    r"/\.well-known/riverscope\.json(?=\s|$))",
    re.ASCII | re.IGNORECASE,
)
GAMES = {
    "ставк": "bet",
    "ставок": "bet",
    "сброс": "fold",
    "фолд": "fold",
    "банк": "pot",
    "блеф": "bluff",
    "ривер": "river",
    "карт": "card",
    "фиш": "chip",
    "покер": "poker",
    "слот": "slot",
    "рулет": "roulette",
    "крупье": "dealer",
    "дилер": "dealer",
    "джекпот": "jackpot",
    "флоп": "flop",
    "туз": "ace",
    "рейз": "raise",
    "корол": "king",
    "дама": "queen",
    "валет": "jack",
    "казино": "casino",
}
logger = logging.getLogger("uvicorn.error")


class Broadcast(streams.Item):
    channel_id: str = ""
    broadcast_id: str = ""
    license: str = ""


class Directory(BaseModel):
    source: streams.Provider
    mode: Literal["search", "streams", "creativeCommon"]
    fetched_at: str
    discovery_pending: StrictBool = False
    items: list[Broadcast] = Field(max_length=24)


class Permission(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    provider: streams.Provider
    channel_id: str
    broadcast_id: str
    language: Literal["en"]
    rights_holder: StrictBool
    simulcast: StrictBool
    transcribe: StrictBool
    public_quotes: StrictBool
    expires_at: str
    audio_path: str


@dataclass(frozen=True)
class Grant:
    stream: dict
    host: str
    path: str
    until: float


def proof_for(provider, row):
    """Only the channel owner's metadata can nominate a publisher."""
    if not streams.LINKS[provider].fullmatch(row.url):
        return None
    if provider == "youtube":
        if not (
            re.fullmatch(r"UC[\w-]{22}", row.channel_id, re.ASCII)
            and re.fullmatch(r"[\w-]{11}", row.broadcast_id, re.ASCII)
            and row.url.endswith("=" + row.broadcast_id)
        ):
            return None
    elif not (
        re.fullmatch(r"[1-9][0-9]{0,19}", row.channel_id)
        and re.fullmatch(r"[a-fA-F0-9]{8}(?:-[a-fA-F0-9]{4}){3}-[a-fA-F0-9]{12}", row.broadcast_id)
    ):
        return None
    text = row.title + ("\n" + row.description if provider == "youtube" else "")
    hosts = {(a or b).lower() for a, b in MARKER.findall(text)}
    if len(hosts) == 1:
        host = hosts.pop()
        publisher.origin(host)
        return host, PROOF
    if hosts:
        return None
    # Standard feed links are accepted without any RiverScope-specific marker.
    links = set(podcast.RSS.findall(text))
    if len(links) == 1:
        host, path = links.pop()
        publisher.origin(host)
        return host.lower(), publisher.validate_path(path)
    return None


def approve(pair, row, stamp, host, data, proof=PROOF):
    provider, topic = pair
    now = time.time()
    if proof == PROOF:
        grant = Permission.model_validate(data)
        if not (
            grant.rights_holder and grant.simulcast and grant.transcribe and grant.public_quotes
        ) or (
            grant.provider,
            grant.channel_id,
            grant.broadcast_id,
        ) != (provider, row.channel_id, row.broadcast_id):
            raise ValueError("Incomplete or mismatched permission")
        path = publisher.validate_path(grant.audio_path)
        expires, guid, credit = timestamp(grant.expires_at), "", {}
    else:
        path, expires, guid, credit = podcast.grant(data, host, row, now)
    if not now < expires <= now + 86400 or not 0 <= now - stamp < TTL:
        raise ValueError("Invalid permission window")
    # Never carry evidence between broadcasts, even if a Kick channel URL is reused.
    identity = f"{provider}\n{row.channel_id}\n{row.broadcast_id}\n{row.started_at}\n{host}\n{path}\n{proof}\n{guid}"
    stream = {
        "id": hashlib.sha256(identity.encode()).hexdigest()[:24],
        "provider": provider,
        "topic": topic,
        "channel": row.channel,
        "source": row.url,
        "proof": publisher.origin(host) + proof,
        **credit,
        "started_at": row.started_at,
    }
    return Grant(stream, host, path, min(expires, stamp + TTL, now + 2 * POLL))


def directory(origin, provider, topic, cc):
    path = "/v1/radio/candidates" if cc else "/v1/live/" + provider
    expected = CC if cc else ("search" if provider == "youtube" else "streams")
    try:
        data = Directory.model_validate_json(streams.read_feed(origin, path, topic, background=True))
        stamp = timestamp(data.fetched_at)
        if data.source != provider or data.mode != expected or not 0 <= time.time() - stamp < TTL:
            raise ValueError("Unexpected directory")
        return data
    except (ValueError, OverflowError, OSError, httpx.HTTPError) as error:
        logger.warning("Watch %s/%s unavailable (%s)", expected, topic, type(error).__name__)
        return None


def inspect(origin, pair):
    provider, topic = pair
    main = directory(origin, provider, topic, False)
    extra = directory(origin, provider, topic, True) if provider == "youtube" else None
    pending = provider == "youtube" and (not extra or extra.discovery_pending)
    unique = {}
    # Resolve overlapping search results using the freshest verification.
    for feed in sorted(filter(None, (main, extra)), key=lambda f: timestamp(f.fetched_at)):
        stamp = timestamp(feed.fetched_at)
        for item in feed.items:
            try:
                if item.live and 0 < timestamp(item.started_at) <= stamp:
                    unique[item.url] = (item, stamp)
            except (ValueError, OverflowError, OSError):
                continue
    available = main or (extra if not pending else None)
    stats = {
        "provider": provider,
        "topic": topic,
        "ok": available is not None,
        "partial": bool(available and not main),
        "live_pending": bool(main and main.discovery_pending),
        "discovery_pending": pending,
        "checked_at": available.fetched_at if available else None,
        "live": len(unique),
        "cc": sum(item.license == CC for item, _ in unique.values()) if provider == "youtube" else 0,
        "approved": 0,
    }
    candidates = []
    for row, stamp in unique.values():
        try:
            if host := proof_for(provider, row):
                candidates.append((pair, row, stamp, host))
        except ValueError:
            continue
    return stats, candidates


class Monitor:
    def __init__(self):
        self.window = radio.Window()
        self.lock = self.window.lock
        self.wake = threading.Event()
        self.changed = threading.Event()
        self.checked = None
        self.feeds = []
        self.grant = None
        self.status = "starting"
        self.offset = 0

    def select(self, grant):
        with self.lock:
            if (self.grant and self.grant.stream["id"]) != (grant and grant.stream["id"]):
                self.window.clear()
                self.status = "connecting" if grant else "searching"
                self.changed.set()
            self.grant = grant

    def current(self):
        with self.lock:
            if self.grant and time.time() >= self.grant.until:
                self.select(None)
            return self.grant and self.grant.stream["id"]

    def scan(self, origin):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda pair: inspect(origin, pair), PAIRS))
        feeds = {pair: stats for pair, (stats, _) in zip(PAIRS, results, strict=True)}
        candidates = [row for _, batch in results for row in batch]
        # Bound work on untrusted publishers. Always recheck the active one first.
        hosts = list(dict.fromkeys(row[-1] for row in candidates))
        with self.lock:
            current = self.current()
            priority = []
            if current:
                previous = (
                    self.grant.host,
                    self.grant.stream["proof"].removeprefix(publisher.origin(self.grant.host)),
                )
                if previous in hosts:
                    priority = [previous]
        if hosts:
            start = self.offset % len(hosts)
            self.offset = start + 3
            hosts = list(dict.fromkeys(priority + hosts[start:] + hosts[:start]))[:4]
        approved = []
        for host, proof in hosts:
            try:
                data = publisher.manifest(host) if proof == PROOF else publisher.rss(host, proof)
            except (ValueError, OSError, http.client.HTTPException):
                continue
            for pair, row, stamp, site in candidates:
                if site != (host, proof):
                    continue
                try:
                    grant = approve(pair, row, stamp, host, data, proof)
                except (ValueError, OSError, OverflowError):
                    continue
                approved.append(grant)
                feeds[pair]["approved"] += 1
        with self.lock:
            self.current()
            eligible = [g for g in approved if g.until > time.time()]
            if self.status == "retrying":
                eligible.sort(key=lambda g: g.stream["id"] == current)
            else:
                eligible.sort(key=lambda g: g.stream["id"] != current)
            self.select(next(iter(eligible), None))
            self.feeds = list(feeds.values())
            self.checked = radio.iso(time.time())

    def snapshot(self):
        with self.lock:
            active = bool(self.current())
            stale = self.checked and time.time() - timestamp(self.checked) >= TTL
            status = self.status if active or not self.checked else "searching"
            if not active and (stale or any(not f["ok"] or f["partial"] for f in self.feeds)):
                status = "degraded"
            return {"checked_at": self.checked, "status": status, "active": active, "feeds": self.feeds}

    def cues(self, sid, question=None):
        rows = self.window.rows(question, GAMES)
        return [
            {
                "id": f"{sid}-{int(start * 1000)}",
                "text": text,
                "start_at": radio.iso(start),
                "end_at": radio.iso(end),
            }
            for text, start, end in rows
        ]

    def speech(self, mature):
        with self.lock:
            if not mature or not (sid := self.current()):
                return {"stream": None, "segments": []}
            return {"stream": self.grant.stream, "segments": self.cues(sid)}

    def search(self, sid, question):
        with self.lock:
            if not sid or sid != self.current():
                return []
            stream = self.grant.stream
            return [
                {
                    **cue,
                    "kind": "watch",
                    "stream_id": sid,
                    "source": stream["source"],
                    "author": f"{stream['channel']} · {cue['start_at'][11:19]} UTC",
                    **{
                        k: stream[k]
                        for k in ("credit", "license", "license_url", "audio_source", "proof")
                        if k in stream
                    },
                }
                for cue in self.cues(sid, question)
            ]

    def run(self, stop, origin, model):
        threading.Thread(target=self.listen, args=(stop, model), daemon=True).start()
        while not stop.is_set():
            self.wake.clear()
            try:
                self.scan(origin)
            except Exception as error:  # noqa: BLE001 - preserve the next scan after any upstream failure
                self.select(None)
                logger.warning("Watch scan failed (%s)", type(error).__name__)
            self.wake.wait(POLL)
        self.select(None)

    def listen(self, stop, model):
        retry = 2
        while not stop.is_set():
            self.changed.clear()
            with self.lock:
                sid = self.current()
                grant = self.grant
            if not grant:
                retry = 2
                self.changed.wait(POLL)
                continue
            try:
                rec = radio.recognizer(model)
                if self.current() != sid:
                    continue
                with publisher.audio(grant.host, grant.path) as response:
                    reader = LiveReader(
                        response, lambda sid=sid: not stop.is_set() and self.current() == sid
                    )
                    with closing(radio.decode_mp3(reader)) as frames:
                        heard = time.monotonic()
                        for text, start, end in radio.transcribe(rec, frames, stop):
                            with self.lock:
                                if self.current() != sid or stop.is_set():
                                    break
                                if text:
                                    heard = time.monotonic()
                                    self.window.publish(text, start, end)
                                    self.status = "listening"
                                    retry = 2
                                elif time.monotonic() - heard > 90:
                                    raise TimeoutError("No speech")
                        else:
                            raise EOFError("Stream disconnected")
            except Exception as error:  # noqa: BLE001 - isolate network and native decoder errors
                with self.lock:
                    if self.current() != sid:
                        retry = 2
                        continue
                    self.status = "retrying"
                logger.warning("Watch audio unavailable (%s)", type(error).__name__)
                self.changed.wait(retry)
                retry = min(60, 2 * retry)


class LiveReader:
    """Limit input to real-time MP3 traffic and check authorization on every read."""

    def __init__(self, response, allowed):
        self.response = response
        self.allowed = allowed
        self.start = time.monotonic()
        self.total = 0

    def read(self, n):
        if not self.allowed() or self.total > 65536 + 48000 * (time.monotonic() - self.start):
            return b""
        # read1 returns control between socket reads, including on a trickle of bytes.
        block = bytearray()
        deadline = time.monotonic() + 12
        while len(block) < min(n, 16384):
            chunk = self.response.read1(min(n, 16384) - len(block))
            if not self.allowed() or time.monotonic() >= deadline:
                return b""
            if not chunk:
                break
            block.extend(chunk)
        self.total += len(block)
        return bytes(block)
