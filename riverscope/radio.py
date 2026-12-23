"""One shared, ephemeral NOAA radio transcript. No visitor controls the audio URL."""

import http.client
import logging
import re
import sqlite3
import threading
import time
from contextlib import closing
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from typing import Literal, get_args

import httpx

from . import speech

Station = Literal["WWG98", "WWF83", "WXM99"]
STATIONS = get_args(Station)
RATE = 16_000
WINDOW = 12
RETENTION = 900
logger = logging.getLogger("uvicorn.error")


def iso(timestamp):
    return datetime.fromtimestamp(timestamp, UTC).isoformat(timespec="milliseconds")


# Small bilingual query expansion. Always cite the unmodified English ASR passage.
WEATHER = {
    "ветер": "wind",
    "ветр": "wind",
    "температур": "temperature",
    "снег": "snow",
    "снеж": "snow",
    "облач": "cloud",
    "осад": "precipitation",
    "давлен": "pressure",
    "дожд": "rain",
    "влажн": "humidity",
    "туман": "fog",
    "гроз": "thunder",
    "прогноз": "forecast",
    "видимост": "visibility",
    "миннесот": "minnesota",
    "холод": "cold",
    "мороз": "freez",
    "предупрежден": "warning",
}
_RECENT = (
    "последним последнее последнюю последний последние недавно сейчас latest last recently recent now"
)
_FILLER = """
прозвучало прозвучала звучало фрагмент отрывок слышно слышали сообщили передали сказали
только что радио было most just heard passage radio and or услышали произнесли
рассказывают каков какова какая какой сколько градусов сильный скорость
"""
RECENT = set(_RECENT.split())
IGNORE = RECENT | set(_FILLER.split())


def query(question, glossary=WEATHER):
    tokens = speech.tokens(question)
    recent = bool(RECENT.intersection(tokens))
    terms = speech.terms(" ".join(t for t in tokens if t not in IGNORE))
    keys = {next((v for k, v in glossary.items() if t.startswith(k)), t) for t in terms}
    return recent, keys


class Window:
    """One ephemeral FTS window per independent audio source."""

    def __init__(self):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(":memory:", isolation_level=None, check_same_thread=False)
        self.db.execute("CREATE VIRTUAL TABLE cues USING fts5(text, start UNINDEXED, end UNINDEXED)")

    def clear(self):
        with self.lock:
            self.db.execute("DELETE FROM cues")

    def publish(self, text, start, end):
        with self.lock:
            self._expire()
            if text.strip():
                self.db.execute("INSERT INTO cues VALUES (?,?,?)", (text.strip()[:480], start, end))

    def _expire(self):
        self.db.execute("DELETE FROM cues WHERE end <= ?", (time.time() - RETENTION,))

    def rows(self, question=None, glossary=WEATHER):
        with self.lock:
            self._expire()
            if question is None:
                return self.db.execute("SELECT * FROM cues ORDER BY rowid").fetchall()
            recent, keys = query(question, glossary)
            if keys:
                match = " AND ".join(f'"{key}"*' for key in sorted(keys))
                rows = self.db.execute(
                    "SELECT * FROM cues WHERE cues MATCH ? ORDER BY rowid DESC LIMIT 3", (match,)
                )
            elif recent:
                rows = self.db.execute("SELECT * FROM cues ORDER BY rowid DESC LIMIT 1")
            else:
                return []
            return rows.fetchall()


class Transcript(Window):
    def __init__(self):
        super().__init__()
        self.station = STATIONS[0]
        self.status = "offline"
        self.youtube = None

    def tune(self, station, youtube):
        if station not in STATIONS:
            raise ValueError("Unknown receiver")
        with self.lock:
            if station != self.station:
                self.clear()
                self.station = station
                self.status = "warming"
            self.youtube = youtube

    def publish(self, text, start, end):
        with self.lock:
            super().publish(text, start, end)
            self.status = "listening"

    def _expire(self):
        super()._expire()
        if (
            self.youtube
            and time.time() - datetime.fromisoformat(self.youtube["checked_at"]).timestamp() >= 300
        ):
            self.youtube = None

    def _cue(self, text, start, end):
        return {
            "id": f"{self.station}-{int(start * 1000)}",
            "text": text,
            "start_at": iso(start),
            "end_at": iso(end),
        }

    def snapshot(self):
        with self.lock:
            rows = self.rows()
            return {
                "station": self.station,
                "status": self.status,
                "youtube": self.youtube,
                "segments": [self._cue(*row) for row in rows],
            }

    def search(self, station, question):
        with self.lock:
            if station != self.station:
                return []
            rows = self.rows(question)
            source = f"https://bemidjiwx.org/youtube-livestreams.php#{station.lower()}"
            docs = []
            for text, start, end in rows:
                link = source
                if (
                    self.youtube
                    and datetime.fromisoformat(self.youtube["started_at"]).timestamp() <= start
                ):
                    link = self.youtube["url"]
                cue = self._cue(text, start, end)
                docs.append(
                    {
                        **cue,
                        "kind": "radio",
                        "station": station,
                        "source": link,
                        "author": f"{station} · {cue['start_at'][11:19]} UTC",
                    }
                )
            return docs


def verified(collector):
    """Ask the local Go collector for fresh public simulcasts. Never use its URL to fetch audio."""
    try:
        with httpx.Client(trust_env=False, timeout=10) as client:
            data = client.get(collector + "/v1/radio/youtube").raise_for_status().json()
        now = time.time()
        checked = data["checked_at"]
        if not 0 <= now - datetime.fromisoformat(checked).timestamp() < 300:
            return {}
        return {
            item["station"]: {**item, "checked_at": checked}
            for item in data["items"]
            if item["station"] in STATIONS
            and re.fullmatch(r"https://www\.youtube\.com/watch\?v=[\w-]{11}", item["url"], re.ASCII)
            and datetime.fromisoformat(item["started_at"]).timestamp() <= now
        }
    except (httpx.HTTPError, KeyError, ValueError, TypeError):
        return {}


# Retain one model while each connection owns its own streaming decoder state.
_decode = threading.Lock()


@lru_cache(maxsize=1)
def recognizer(model):
    import sherpa_onnx

    root = Path(model)
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        tokens=str(root / "tokens.txt"),
        num_threads=1,
        **{
            name: str(root / f"{name}-epoch-99-avg-1.int8.onnx")
            for name in ("encoder", "decoder", "joiner")
        },
    )


def audio(station):
    if station not in STATIONS:
        raise ValueError("Unknown receiver")
    with closing(http.client.HTTPSConnection("wxr.bemidjiwx.org", timeout=20)) as conn:
        conn.request("GET", "/" + station, headers={"User-Agent": "RiverScope/1.0"})
        with conn.getresponse() as response:
            if response.status != 200 or response.headers.get_content_type() != "audio/mpeg":
                raise OSError("Receiver unavailable")

            yield from decode_mp3(response)


def decode_mp3(response):
    import miniaudio

    class Source(miniaudio.StreamableSource):
        def read(self, n):
            return response.read(n)

    yield from miniaudio.stream_any(
        Source(),
        source_format=miniaudio.FileFormat.MP3,
        output_format=miniaudio.SampleFormat.FLOAT32,
        nchannels=1,
        sample_rate=RATE,
        frames_to_read=RATE,
    )


def complete_words(tokens, timestamps, pending, duration):
    """Keep the last SentencePiece word until we see whether the next block extends it."""
    # This model marks the first piece of each word with a space. A receiver
    # can connect mid-word, so discard an initial suffix without a prefix.
    starts = [i for i, piece in enumerate(tokens) if piece.startswith(" ")]
    if not starts:
        return pending + "".join(tokens) if pending else "", "", duration
    first = 0 if pending else starts[0]
    last = starts[-1]
    ready = (pending + "".join(tokens[first:last])).strip()
    tail = "".join(tokens[last:]).strip()
    return ready, tail, min(duration, timestamps[last])


def transcribe(rec, frames, stop):
    # MP3 arrives in bursts. Anchor the first block to reception, then use the
    # sample clock so CPU time and buffering cannot accumulate in the timestamps.
    stream = rec.create_stream()
    elapsed = 0
    origin = None
    first = True
    pending = ""
    cue_start = None
    for samples in frames:
        if stop.is_set():
            return
        stream.accept_waveform(RATE, samples)
        elapsed += len(samples)
        if first:
            estimate = time.time() - elapsed / RATE
            origin = min(origin, estimate) if origin is not None else estimate
        while rec.is_ready(stream):
            with _decode:
                rec.decode_stream(stream)
        if elapsed >= WINDOW * RATE:
            duration = elapsed / RATE
            now = time.time()
            first = False
            if now - origin - duration > 45:
                raise TimeoutError("Audio fell behind")
            end = origin + duration
            if end - now > 1:
                raise ValueError("Invalid stream clock")
            text, pending, boundary = complete_words(
                rec.tokens(stream), rec.timestamps(stream), pending, duration
            )
            cue_end = origin + boundary
            yield text.capitalize(), cue_start if cue_start is not None else origin, cue_end
            cue_start = cue_end
            # Retain the encoder and buffered frames across passage boundaries.
            rec.reset(stream)
            origin, elapsed = end, 0


def listen(stop, model, collector, index):
    """Run once per hosted process. Reconnect without blocking other feeds or chat."""
    rec = None
    retry = 2
    refresh_at = 0
    feeds = {}
    index.status = "warming"
    while not stop.is_set():
        try:
            if rec is None:
                rec = recognizer(model)
            if time.monotonic() >= refresh_at:
                feeds = verified(collector)
                refresh_at = time.monotonic() + (185 if feeds else 60)
            station = next(iter(feeds), index.station)
            index.tune(station, feeds.get(station))
            with closing(audio(station)) as frames:
                last_speech = time.monotonic()
                for text, start, end in transcribe(rec, frames, stop):
                    if text:
                        last_speech = time.monotonic()
                    elif time.monotonic() - last_speech > 90:
                        raise TimeoutError("No speech from receiver")
                    index.publish(text, start, end)
                    retry = 2
                    if time.monotonic() >= refresh_at:
                        feeds = verified(collector)
                        refresh_at = time.monotonic() + (185 if feeds else 60)
                        if feeds and station not in feeds:
                            break
                        index.tune(station, feeds.get(station))
                else:
                    if not stop.is_set():
                        raise EOFError("Receiver disconnected")
        except Exception as error:  # noqa: BLE001 - isolate native decoder and network errors
            index.status = "retrying" if rec else "offline"
            logger.warning("Radio %s unavailable (%s)", index.station, type(error).__name__)
            if len(feeds) > 1:
                feeds.pop(index.station, None)
            stop.wait(retry)
            retry = min(60, retry * 2)
