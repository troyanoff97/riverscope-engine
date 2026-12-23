# RiverScope · Engine

[![Engine checks](https://github.com/troyanoff97/riverscope-engine/actions/workflows/checks.yml/badge.svg)](https://github.com/troyanoff97/riverscope-engine/actions/workflows/checks.yml)
[![Publish explorer](https://github.com/troyanoff97/riverscope-engine/actions/workflows/pages.yml/badge.svg)](https://github.com/troyanoff97/riverscope-engine/actions/workflows/pages.yml)

[**Спросить Qwen на сайте**](https://troyanoff97.github.io/riverscope-engine/#live/kick) · [**Explore in English**](https://troyanoff97.github.io/riverscope-engine/?lang=en) · [Go collector](https://github.com/troyanoff97/riverscope-collector) · [Import results](https://troyanoff97.github.io/riverscope-engine/#pipeline) · [Run locally](#run-locally)

How did Brian Rast win the final hand of the 2023 Poker Players Championship? RiverScope reconstructs the 26 steps of [hand 85](https://troyanoff97.github.io/riverscope-engine/#poker/85), shows the pot at each decision and checks the final stacks against the source. The same search box finds a CS2 clutch or a monthly gaming report.

[![RiverScope showing a fourth-street raise, the 2.3 million chip pot and a synchronized action log](web/assets/replay.png)](https://troyanoff97.github.io/riverscope-engine/#poker/85)

**[Try the hosted RAG](https://troyanoff97.github.io/riverscope-engine/#live/kick)** · [Index status](https://riverscope-collector.onrender.com/v1/index) · [Refresh history](https://github.com/troyanoff97/riverscope-collector/actions/workflows/refresh.yml)

Pick **Кто сейчас в эфире?** for Kick or **Покажи последние видео** for YouTube. Compare the immediate browser matches with the server's cited answer. Press `/` and choose a suggested question to try the 200 published archive records. The full research corpus runs locally. No account, browser model download or API key is required for the demo.

## Ask about spoken words

[**Live poker and casino monitor**](https://troyanoff97.github.io/riverscope-engine/#speech/watch) · [Permission formats, API and limits](docs/watch.md) · [Latest scan](https://riverscope-collector.onrender.com/v1/watch)

The worker checks public Kick and YouTube listings, follows a linked Podcasting 2.0 feed or explicit permission, and transcribes an eligible broadcaster's own MP3 automatically. One English game stream can be active at a time. Confirm 18+ and ask **Что прозвучало последним?** for a UTC citation. With no eligible source, the page shows actual scan counts and a separate archive demo.

[**WildsBet · timestamped observations · 18+**](https://troyanoff97.github.io/riverscope-engine/#speech/wildsbet) · [How the two sources differ](docs/watch.md#wildsbet-example)

Ask **Когда сменилась игра?** to find a manual note from the casino broadcast. Ask **Когда начался эфир?** to query a recent YouTube API result for the same video. There is no voice transcript for this stream.

[**WPT Rolling Thunder · 18+**](https://troyanoff97.github.io/riverscope-engine/#speech/wpt) — Ask **Кто собрал стрит на ривере?** and play **02:43** to see the cards. Then try **Когда он сбросил карты?** at **07:04**. This archived excerpt from the real World Poker Tour final table has 51 aligned passages, Russian and English subtitles and links to the matching YouTube moments. See [the recording and its CC BY 3.0 review](https://commons.wikimedia.org/wiki/File:Incredibly_Unbelievable_Fold_on_the_World_Poker_Tour.webm).

[**Live speech with UTC timestamps**](https://troyanoff97.github.io/riverscope-engine/#speech/live) · [Live index](https://riverscope-collector.onrender.com/v1/radio) · [Source and implementation](docs/live-radio.md)

Watch a new passage appear, then ask **Что прозвучало последним?**. A shared worker transcribes a NOAA Weather Radio feed also broadcast on YouTube. The server indexes the last 15 minutes while awake. Qwen selects cited speech from that window. Radio and video delays can differ. This unofficial demo may contain errors.

[Casino game development · 18+](https://troyanoff97.github.io/riverscope-engine/#speech/casino) · [Godot for web games](https://troyanoff97.github.io/riverscope-engine/#speech) · [Speech build](https://github.com/troyanoff97/riverscope-engine/actions/workflows/speech.yml)

Ask **Сколько экранов у игрового автомата?** and select **Слушать 04:50** to compare the answer with Tim Stoddard's voice. Whisper small transcribed three openly licensed recordings. The published sample contains 224 timestamped passages in English with Russian translations. Search runs against the spoken text. Qwen returns evidence IDs and the server resolves them to passages. Playback uses the conference archive or the WPT recording hosted on Wikimedia Commons. The [source and licensing notes](docs/speech.md) describe review and publication. A [separate worker](docs/speech-live.md) accepts audio chunks from an authorized encoder.

## A one-minute tour

| Open | Try | Screenshots |
| --- | --- | --- |
| [Poker](https://troyanoff97.github.io/riverscope-engine/#poker/85) | Click the last action, then step back to the raise. Unknown cards stay hidden. | [Desktop](web/assets/replay.png) · [Mobile](docs/replay-mobile.png) |
| [Esports](https://troyanoff97.github.io/riverscope-engine/#cs2) | Follow the surviving side through a 1v3. A round can end on the bomb timer. | [Desktop](docs/cs2.png) · [Mobile](docs/cs2-mobile.png) |
| [Casino](https://troyanoff97.github.io/riverscope-engine/#casino/2026-11) | Switch from slots to poker. Check the result in the regulator’s workbook and PDF. | [Desktop](docs/casino.png) · [Mobile](docs/casino-mobile.png) |
| [Streams](https://troyanoff97.github.io/riverscope-engine/#live) | Ask who is streaming CS2 in Russian, then follow the cited channel. Qwen runs on the server. The local edition can also answer offline. | [Reproduce the RAG pipeline](docs/stream-rag.md) |
| [Pipeline](https://troyanoff97.github.io/riverscope-engine/#pipeline) | Replay an interrupted transfer, an HTTP 429 and a successful range request. | [Recorded run](https://github.com/troyanoff97/riverscope-collector/blob/main/reports/loopback.json) |

The explorer opens in Russian. Switch languages in the header to keep the same hand, round, month or streaming provider in view. The [source status panel](https://troyanoff97.github.io/riverscope-engine/#pipeline) reads the collector’s [runtime status](https://riverscope-collector.onrender.com/v1/status) independently of the recorded imports. It shows the last successful refresh, error category and next permitted retry when available. Restarting the collector clears this history.

Press `/` to search. Try `Rast`, `Mirage 1v3` or `2024-12`. GitHub Pages serves a compact selection of real records with browser-side search. [Streams](https://troyanoff97.github.io/riverscope-engine/#live) uses the Go service on Render, which may need a minute to wake up. The default view lists [live CS2 streams on Kick](https://troyanoff97.github.io/riverscope-engine/#live/kick). Choose Poker in the topic menu to switch. The UI hides streams marked 18+ until the viewer confirms their age. [YouTube](https://troyanoff97.github.io/riverscope-engine/#live/youtube) lists recent PokerStars, ESL Counter-Strike and Inside Asian Gaming publications via channel feeds. [YouTube casino coverage](https://troyanoff97.github.io/riverscope-engine/#live/youtube/casino) includes direct links to timestamped chapters when a matching publisher description supplies them. Only the YouTube Data API can confirm live status here. Kick listings and broader YouTube search require [server credentials](https://github.com/troyanoff97/riverscope-collector#live-discovery). Search the selected feed by channel, title, language or available description. [Hosted and local RAG](docs/stream-rag.md) index temporary metadata. The local edition also supports authorized captions. Videos stay on their platforms.

## What the import found

| Source | Input processed | Result | Local processing |
| --- | ---: | --- | ---: |
| [PHH v2](docs/poker.md) | 21,616,175 hand histories | 21,615,775 distinct keys, 83 verified WSOP replays and 1,537 replay steps | 280.678 s |
| [CS2RB](docs/sources.md#counter-strike-2) | 4,768,984 sampled states | 273,053 rounds in 5,725 matches, 2,017 wins from a sampled 1v3, 28 public examples | 17.863 s |
| [Pennsylvania gaming reports](docs/sources.md#pennsylvania-online-gaming) | 89 months | 267 of 267 category totals agree at PDF precision | 23.890 s |
| [Open media](docs/sources.md#multimedia) | 56 files | One photographic image, one 75-frame GIF and 54 Ogg effects indexed | 0.869 s |

Timings come from the [exported counters](web/data) on an Apple M1. The poker job averaged about **77,014 records/s** across active ingestion and collision reconciliation. The CS2 job processed about **266,976 states/s** including verification, extraction, indexing and selection. The timers exclude downloading. The separate [5,000 requests/s test](https://github.com/troyanoff97/riverscope-collector#verify-performance-and-recovery) used synthetic pages on localhost and measured HTTP and JSON decoding.

**A source ID is sometimes ambiguous.** The iPoker logs reuse 147 IDs. Discarding later occurrences would lose 400 records. Search `ipn-3406831608` locally to see two hands with different player counts and pots. RiverScope keeps both, assigns a stable archive position to the second and leaves the winner unknown when a history ends before settlement. [Investigation and reproduction](docs/poker.md#full-run) · [Local search screenshot](docs/local-search.png)

## Architecture

```mermaid
flowchart LR
    A[Go collector] -->|Verified files and manifests| B[Python import jobs]
    B -->|File history and export counts| C[(PostgreSQL)]
    B -->|Archive positions and round indexes| D[(DuckDB and Parquet)]
    B -->|Selected JSON| E[GitHub Pages]
    C --> F[Local FastAPI]
    D --> F
    F -->|Retrieved evidence| G[Local llama.cpp]
    G -->|Selected passages| F
    F --> H[Local explorer]
    A -->|Short-lived platform results| E
    A -->|Per-feed snapshots| I[(Temporary FTS5)]
    I --> F
    J[Local VTT and SRT] --> F
    K[Scheduled Actions] -->|Refresh| A
    E -->|Ask via Go| L[Hosted Python + Qwen]
    I --> L
    L -->|Checked citations| E
```

The collector can resume a validated partial transfer. Python commits each poker batch and its next ZIP member together in DuckDB. PostgreSQL independently tracks file versions and export counts. In a replay of the [ledger import](docs/ledger.md), all **31 files** retained one version each, totaling **3,355,803,564 bytes**. This includes the small PHH v1 fixture. Hand counts use v2 alone. Failed validation leaves the last published JSON intact.

## Run locally

Use Docker Compose and two sibling checkouts. The commands below create a local database password on the first run. No platform credentials are needed for the archive.

```sh
git clone https://github.com/troyanoff97/riverscope-collector.git
git clone https://github.com/troyanoff97/riverscope-engine.git
cd riverscope-engine
mkdir -p data models
test -e .env || (umask 077 && printf 'POSTGRES_PASSWORD=%s\n' "$(openssl rand -hex 20)" > .env)
docker compose up --build -d
```

Open [the explorer](http://127.0.0.1:8000/), [FastAPI documentation](http://127.0.0.1:8000/docs) or [Go health](http://127.0.0.1:8080/healthz). The bundled examples work before downloading archives. Check [index availability](http://127.0.0.1:8000/api/health) to see which datasets are mounted. Use `docker compose down` to stop the stack.

### Build the full archive

For the import jobs use Python 3.12 and Go 1.24 or later. The full data directory in this run occupied about 4.8 GiB. Allow additional space for temporary files, dependencies and the optional model.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-dev.txt
(cd ../riverscope-collector && go build -o ../riverscope-engine/.venv/bin/collector ./cmd/collector)
```

1. Follow the [PHH guide](docs/poker.md#reproduce-the-import). The 4.8 MB v1 fixture checks the workflow quickly. For full search, keep `data/phh-v2.zip` together with `data/poker.duckdb`.
2. Run the [CS2, report and media jobs](docs/sources.md). The CS2 reader uses `data/cs2/index.parquet` and the extracted map files.
3. Rebuild the image to include your JSON exports. Register only the manifests you downloaded. The following example assumes both PHH versions and all three other imports.

```sh
docker compose up --build -d
docker compose exec engine python -m riverscope.ledger \
  data/phh-v1.zip.json data/phh-v2.zip.json data/cs2rb.zip.json data/pgcb data/media --stats web/data
curl -fsS http://127.0.0.1:8000/api/ledger
curl -fsS 'http://127.0.0.1:8000/api/search?q=ipn-3406831608'
curl -fsS 'http://127.0.0.1:8000/api/hands/ipn-3406831608-at-14843-445'
curl -fsS 'http://127.0.0.1:8000/api/rounds?q=Mirage%201v3'
```

### Offline answers with sources

The optional model is [Qwen2.5-0.5B-Instruct](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) served by llama.cpp. Download the weights and start the model profile while online. Archive search and answers then work locally, including when external URLs are unreachable.

```sh
curl -fL --retry 3 https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/main/qwen2.5-0.5b-instruct-q4_k_m.gguf -o models/small.gguf
echo '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db  models/small.gguf' | shasum -a 256 -c -
LOCAL_LLM_URL=http://llm:8081/v1 docker compose --profile model up --build -d
curl -fsS http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"question":"How did Brian Rast win the last WSOP hand?"}'
```

For Kick and YouTube, open **Streams** to index a feed. Try `Кто стримит CS2 на Kick?` or `Что опубликовал PokerStars на YouTube?`. The [stream RAG guide](docs/stream-rag.md) covers background refresh, question routing, timed captions, evidence selection, expiry and an offline test.

Use **Search local archive** or **Ask local model** in the local search dialog. Retrieval uses structured filters and exact IDs. For hands, rounds and reports, the model selects evidence from the top record using a constrained JSON schema. Python validates every selected index and renders the original passages with the source. If the model is unavailable, the response identifies itself as a retrieved record. Missing evidence returns an empty source list. Stop the model with `docker compose --profile model down`.

## Verification and credits

```sh
ruff check riverscope tests
python -m pytest -q
node --test tests/feed-search.test.mjs
for script in web/*.js; do node --check "$script"; done
```

Set `RIVERSCOPE_TEST_DSN` to a disposable PostgreSQL database to enable the database integration tests. CI also builds and probes the container. [Go tests and recovery details](https://github.com/troyanoff97/riverscope-collector#verify-performance-and-recovery) live in the companion repository.

[Juho Kim’s PHH](docs/poker.md#attribution) and [William Bishop’s CS2RB](docs/sources.md#counter-strike-2) are adapted under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). [Media credits](docs/sources.md#multimedia) cover the CC0 images and sounds. The viewer uses two Kenney effects and bundles [Manrope](web/assets/manrope-license.txt) and [IBM Plex Mono](web/assets/mono-license.txt). Monthly figures link to the Pennsylvania Gaming Control Board’s original reports. [Sources and privacy](https://troyanoff97.github.io/riverscope-engine/#sources)
