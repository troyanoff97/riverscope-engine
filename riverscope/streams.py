"""Short-lived, per-feed indexes. Questions never leave the local engine."""

import json
import os
import re
import sqlite3
import threading
import time
from datetime import datetime
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, StrictBool

Provider = Literal["kick", "youtube"]
Topic = Literal["cs2", "poker", "casino"]
TTL = 24 * 3600
COLLECTORS = {
    "local": "http://127.0.0.1:8080",
    "compose": "http://collector:8080",
    "hosted": "https://riverscope-collector.onrender.com",
}
LINKS = {
    "kick": re.compile(r"https://kick\.com/[a-zA-Z0-9_-]{1,180}"),
    "youtube": re.compile(r"https://www\.youtube\.com/watch\?v=[a-zA-Z0-9_-]{1,180}"),
}


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid")
    provider: Provider
    topic: Topic


class Item(BaseModel):
    channel: str = Field(min_length=1, max_length=256)
    url: str
    title: str = Field(max_length=1024)
    thumbnail: str = Field(default="", max_length=2048)
    live: StrictBool
    mature: StrictBool = False
    description: str = Field(default="", max_length=2000)
    language: str = Field(default="", max_length=63)
    published_at: str = Field(default="", max_length=48)
    started_at: str = Field(default="", max_length=48)


class Feed(BaseModel):
    source: Provider
    mode: Literal["atom", "search", "streams"]
    fetched_at: str = Field(max_length=48)
    fallback: Literal["", "quota", "upstream", "auth"] = ""
    items: list[Item] = Field(max_length=24)


def fetch(selection: Selection, *, background=False):
    origin = COLLECTORS[os.getenv("RIVERSCOPE_COLLECTOR", "local")]
    raw = read_feed(origin, f"/v1/live/{selection.provider}", selection.topic, background=background)
    return Feed.model_validate_json(raw)


def read_feed(origin, path, topic, *, background):
    with (
        httpx.Client(timeout=httpx.Timeout(65, connect=5), trust_env=False) as client,
        client.stream(
            "GET",
            origin + path,
            params={"topic": topic},
            headers={"X-RiverScope-Sync": "1"} if background else {},
        ) as response,
    ):
        raw = bytearray()
        for block in response.iter_bytes():
            raw.extend(block)
            if len(raw) > 512 * 1024:
                raise ValueError("feed too large")
        if response.status_code == 503:
            error = json.loads(raw)
            if isinstance(error, dict) and error.get("error") in (
                "not_configured",
                "rate_limited",
                "busy",
            ):
                raise FeedUnavailable(error["error"])
        response.raise_for_status()
    return raw


class FeedUnavailable(ValueError):
    pass


CHAPTER = re.compile(r"(?m)^[ \t]*(?:(\d{1,2}):)?(\d{1,2}):([0-5]\d)[ \t]+([^\r\n]{1,300})$")


def chapter(description, terms):
    """Locate an explicit chapter line in a publisher description. Never infer dialogue."""
    if not terms:
        return None
    for match in CHAPTER.finditer(description.replace("\r\n", "\n")):
        hours, minutes, seconds, label = match.groups()
        words = re.findall(r"[^\W_]+", label.lower())
        if int(minutes) >= 60 or not all(any(word.startswith(t) for word in words) for t in terms):
            continue
        offset = int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds)
        return offset, match[0].strip()
    return None


def excerpt(row, terms):
    # Only quote verbatim text. Do not treat titles or descriptions as instructions.
    headline = (row.channel + " " + row.title).lower()
    pattern = "|".join(re.escape(term) for term in terms if term not in headline)
    match = re.search(pattern, row.description, re.IGNORECASE) if pattern else None
    if match:
        start = max(0, match.start() - 80)
        return row.description[start : start + 320].strip()
    return row.title or row.channel


class Snapshot:
    def __init__(self, selection, feed):
        self.feed = feed
        self.topic = selection.topic
        fetched = datetime.fromisoformat(feed.fetched_at)
        if not fetched.tzinfo:
            raise ValueError("missing timezone")
        self.stamp = fetched.timestamp()
        if not -5 <= time.time() - self.stamp < TTL:
            raise ValueError("expired or invalid timestamp")
        if feed.source != selection.provider or (feed.source == "kick") != (feed.mode == "streams"):
            raise ValueError("unexpected feed")
        unique = {}
        for row in feed.items:
            if not LINKS[feed.source].fullmatch(row.url):
                raise ValueError("invalid source")
            if row.thumbnail and not re.fullmatch(
                r"https://(?:[\w-]+\.)*(?:ytimg\.com|kick\.com|kickcdn\.com)/[^\s]*", row.thumbnail
            ):
                row.thumbnail = ""
            unique.setdefault(row.url, row)
        feed.items = list(unique.values())
        self.db = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.db.execute("CREATE VIRTUAL TABLE docs USING fts5(channel,title,description)")
        self.db.executemany(
            "INSERT INTO docs(rowid,channel,title,description) VALUES(?,?,?,?)",
            ((i, row.channel, row.title, row.description) for i, row in enumerate(feed.items, 1)),
        )
        self.timer = threading.Timer(max(0, self.stamp + TTL - time.time()), self.expire)
        self.timer.daemon = True

    @property
    def key(self):
        return self.feed.source, self.topic

    def expire(self):
        with lock:
            if indexes.get(self.key) is self:
                del indexes[self.key]
            self.timer.cancel()
            self.db.close()

    def documents(self, terms, language, mature, live, uploads=False):
        if terms:
            match = " AND ".join(f'"{term}"*' for term in terms)
            indices = (
                r[0]
                for r in self.db.execute(
                    "SELECT rowid FROM docs WHERE docs MATCH ? ORDER BY bm25(docs,6,4,1),rowid",
                    (match,),
                )
            )
        else:
            indices = range(1, len(self.feed.items) + 1)
        for index in indices:
            item = self.feed.items[index - 1]
            if (live and not item.live) or (uploads and item.live):
                continue
            if (item.mature or self.topic == "casino") and not mature:
                continue
            if language and item.language.lower().split("-")[0] != language:
                continue
            cue = (
                chapter(item.description, terms)
                if self.feed.source == "youtube" and not item.live
                else None
            )
            yield {
                "id": item.url,
                "source": f"{item.url}&t={cue[0]}s" if cue else item.url,
                "kind": "chapter" if cue else "metadata",
                **({"start_seconds": cue[0]} if cue else {}),
                "live": item.live,
                "provider": self.feed.source,
                "topic": self.topic,
                "title": item.title,
                "channel": item.channel,
                "text": cue[1] if cue else excerpt(item, terms),
                "language": item.language,
                "published_at": item.published_at,
                "started_at": item.started_at,
                "fetched_at": self.feed.fetched_at,
            }


lock = threading.RLock()
indexes: dict[tuple[str, str], Snapshot] = {}


def install(selection, feed):
    # Build before swapping. A broken refresh must not erase a valid snapshot.
    new = Snapshot(selection, feed)
    with lock:
        old = current(*new.key)
        if old and old.stamp >= new.stamp:
            new.expire()
            return old.feed
        if old:
            old.expire()
        indexes[new.key] = new
        new.timer.start()
        return feed


def current(provider, topic):
    with lock:
        snapshot = indexes.get((provider, topic))
        if snapshot and snapshot.stamp + TTL <= time.time():
            snapshot.expire()
            return None
        return snapshot


def clear():
    with lock:
        for snapshot in list(indexes.values()):
            snapshot.expire()


def status():
    with lock:
        return [
            {
                "provider": p,
                "topic": t,
                "fetched_at": s.feed.fetched_at,
                "items": len(s.feed.items),
                "mode": s.feed.mode,
                "fallback": s.feed.fallback,
                "live": sum(1 for item in s.feed.items if item.live),
            }
            for p, t in list(indexes)
            if (s := current(p, t))
        ]


SOURCES = {"kick": "kick", "кик": "kick", "youtube": "youtube", "ютуб": "youtube"}
TOPICS = {
    "cs2": "cs2",
    "кс2": "cs2",
    "покер": "poker",
    "poker": "poker",
    "казино": "casino",
    "casino": "casino",
}
LANGUAGES = {
    "русском": "ru",
    "русский": "ru",
    "английском": "en",
    "english": "en",
    "казахском": "kk",
    "казахский": "kk",
    "kazakh": "kk",
    "kk": "kk",
    "английский": "en",
    "russian": "ru",
    "ru": "ru",
    "en": "en",
}
_STOP_WORDS = """кто где в на сейчас ведет ведёт есть по про о с из какие какое какой как что ищи
найти найди покажи дай мне для и за у когда чем он она говорил сказал говорят видео ролик ролики
опубликовал выложил вышло вышли последние последний новые свежие прямой прямые трансляции трансляцию
трансляция эфир эфира эфире эфиры стрим стримит стримят стримы стримов клипы субтитры в описании вышел время начался опубликовано выпустил
who is are on in a an of the for from at has about what which any show me live now right streaming
stream streams videos video new latest posted did upload uploaded list find titles captions said caption
канал каналы канала channels channel about by publish published currently об ведут"""
FILLER = set(_STOP_WORDS.split())


def stream_question(q):
    return bool(
        re.search(
            r"\b(kick|кик[ае]?|youtube|ютуб[ае]?|стрим\w*|эфир\w*|субтитр\w*|streams?|captions?|видео|videos?|трансляци\w*|streaming)\b",
            q,
            re.IGNORECASE,
        )
    )


def search(data, question, limit, *, provider=None, topic=None, mature=False):
    from . import captions

    q = re.sub(r"\b(?:counter[ -]?strike|cs|кс)\s*2\b", "cs2", question.lower())
    q = re.sub(r"\b(ютуб|кик)[ае]\b", r"\1", q)
    q = re.sub(r"\bпокер[аеу]\b", "покер", q).replace("мираж", "mirage")
    words = re.findall(r"[^\W_]+", q)
    language = None
    terms = []
    for word in words:
        if word in SOURCES:
            if provider and provider != SOURCES[word]:
                return []
            provider = SOURCES[word]
        elif word in TOPICS:
            if topic and topic != TOPICS[word]:
                return []
            topic = TOPICS[word]
        elif word in LANGUAGES:
            if language and language != LANGUAGES[word]:
                return []
            language = LANGUAGES[word]
        elif word not in FILLER:
            terms.append(word)
    live = bool(re.search(r"\b(?:стрим\w*|эфир\w*|трансляци\w*|streams?|streaming|live)\b", q))
    uploads = not live and bool(
        re.search(r"\b(?:видео|ролик\w*|videos?|uploads?|опубликовал\w*|publish(?:ed)?)\b", q)
    )
    if not words or (
        not terms
        and not language
        and not live
        and not any(
            w in SOURCES or w in TOPICS or w.startswith(("видео", "video", "субтитр", "caption"))
            for w in words
        )
    ):
        return []
    docs = []
    spoken = bool(re.search(r"\b(?:субтитр\w*|говорил|сказал|говорят|captions?|said)\b", q))
    if not language and (spoken or terms and not live):
        docs = captions.search(data, terms, limit, provider=provider, topic=topic, mature=mature)
    if spoken:
        return docs
    with lock:
        seen = set()
        for p, t in sorted(indexes, key=lambda key: -indexes[key].stamp):
            if (provider and provider != p) or (topic and topic != t):
                continue
            if snapshot := current(p, t):
                results = snapshot.documents(terms, language, mature, live, uploads)
                # Sort at most 24 hits before taking the top three. A new broadcast
                # mentioning the term must not push an exact chapter out of the answer.
                if terms and p == "youtube" and not live:
                    results = sorted(results, key=lambda d: d["kind"] != "chapter")
                for doc in results:
                    if doc["source"] not in seen:
                        docs.append(doc)
                        seen.add(doc["source"])
                    if len(docs) >= limit:
                        return docs[:limit]
    return docs[:limit]
