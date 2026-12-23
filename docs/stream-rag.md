# From a livestream listing to a cited answer

[Ask Qwen on Kick](https://troyanoff97.github.io/riverscope-engine/#live/kick) · [Go feed contract](https://github.com/troyanoff97/riverscope-collector#live-discovery) · [Start the local model](../README.md#offline-answers-with-sources)

A visitor can ask a question without an account. The public page shows instant matches from the current feed while Go forwards the question to FastAPI on Render. Python searches SQLite FTS5, then Qwen2.5 0.5B Instruct selects evidence from at most three records using constrained generation. The model runs alongside Python on CPU. Only the application can construct citations. A question enters the service only when a visitor asks it or selects an example. No external inference service receives it.

Use [timestamped speech](speech.md) for questions about the contents of the two published recordings. It has a separate index and requires a recording ID. Live directory entries only carry metadata.

Use [Index status](https://riverscope-collector.onrender.com/v1/index) to inspect model readiness, item counts, per-feed timestamps and the last successful refresh. The [public dashboard](https://troyanoff97.github.io/riverscope-engine/#pipeline) combines these with provider health.

```mermaid
flowchart LR
    K[Kick API] --> G[Go collector]
    Y[YouTube channel feeds] --> G
    G -->|Current selection| P[Immediate browser matches]
    W[GitHub Actions] -->|Refresh every 10 min| G
    G -->|Validated snapshots| S[(In-memory FTS5)]
    W -->|Whisper + translation| D[Published speech corpus]
    D --> R[Filtered retrieval]
    V[Owned VTT or SRT] --> C[(Local caption index)]
    S --> R[Filtered retrieval]
    C --> R
    R --> Q[Qwen on the same host]
    Q -->|Evidence indices| A[Python validation]
    R -->|Original passages| A
    A --> UI[Quotes and source links]
```

## Public endpoint

```sh
curl --max-time 105 -fsS https://riverscope-collector.onrender.com/v1/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"Кто сейчас в эфире?","domain":"streams","provider":"kick","topic":"cs2","locale":"ru"}'
```

Switch to `{"question":"What did PokerStars publish?","domain":"streams","provider":"youtube","topic":"poker","locale":"en"}` for YouTube. The archive also accepts `{"question":"Кто выиграл раздачу WSOP 85?","domain":"archive"}`. The public archive searches the exact 83 hands, 28 round excerpts and 89 monthly reports in the website exports. Each archive citation includes a deep link to the corresponding hand, round or month.

The [scheduled workflow](https://github.com/troyanoff97/riverscope-collector/actions/workflows/refresh.yml) requests an indexing cycle every ten minutes. It checks model readiness, feed age and counts for CS2, poker and casino on both platforms. At minute 09 an additional discovery step looks for live broadcasts in all three categories. The remaining cycles recheck existing candidates and channel uploads. A [broadcast permission scan](watch.md) checks poker and casino simulcasts on both platforms. Every six hours, the scheduler requests an additional search for YouTube CC videos. The summary shows the data source, item counts, live counts and UTC timestamps. The process also checks for updates every five minutes while awake. Each cycle checks Kick and YouTube. The Go cache retains Atom results for fifteen minutes and API-verified YouTube results for five minutes. Interactive queries can refresh Kick after 90 seconds. The site requires an explicit age confirmation before showing casino results or using them in an answer.

## Verify an iGaming chapter

Open [YouTube · Casino](https://troyanoff97.github.io/riverscope-engine/#live/youtube/casino) and ask `Что про iGaming?`. In a December 2026 sample from Inside Asian Gaming, this found the [06:50 chapter of episode 68](https://www.youtube.com/watch?v=HPY5YOpkCKc&t=410s). Results rotate with channel publications. Chapter search uses explicit timestamps in publisher descriptions. It does not infer speech from a title. Atom can include upcoming broadcasts and assigns no live status. With an API key, the collector verifies live candidates against YouTube video details, separating current streams from upcoming events and previous uploads. Try **Кто сейчас в эфире?** on a feed showing live results. The public site removes live labels after six minutes until a visitor refreshes the feed. A failed API request can fall back to a labeled channel feed.

[Render Free](https://render.com/docs/free) can sleep after 15 idle minutes. A cold start rebuilds the in-memory indexes. [GitHub Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) can delay or drop scheduled runs and disables schedules in public repositories after 60 days of repository inactivity. The demo samples current listings and can miss short broadcasts. Without model inference, the site labels verified retrieval and browser matches separately.

## Reproduce a local run

Start Compose with the model profile as described in the README. The local Go service uses your own Kick application credentials. The three YouTube channel feeds work without a key. A missing provider does not block the other.

Open [Streams](http://127.0.0.1:8000/#live), choose Kick and CS2 and ask `Кто сейчас в эфире?`. Switch to YouTube and Poker and ask `Что опубликовал PokerStars?`. The UI requests a refresh when you open a feed or change the selection. Questions query the existing index without fetching a new feed.

To populate both topics for both providers outside the browser, run the following from the Python environment on the host.

```sh
python -m riverscope.sync --port 8000 --once
curl -fsS http://127.0.0.1:8000/api/streams
curl -fsS http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"domain":"streams","provider":"kick","topic":"cs2","question":"Кто стримит на русском?"}'
```

Omit `--once` for a foreground refresh loop. One worker per provider requests CS2 and poker every five minutes for Kick and every fifteen minutes for YouTube. Failed topics get two bounded retries. The local worker omits casino by default. Stop the worker with Ctrl+C. `--once` exits with code 1 for a partial refresh and leaves successful indexes available. Each worker sends requests only to the local FastAPI port.

| Local endpoint | Contract |
| --- | --- |
| `POST /api/streams/sync` | Supply `{"provider":"youtube","topic":"poker"}`. Only fixed providers, topics and collector origins are accepted. The response includes the feed and an `offline` flag. |
| `GET /api/streams` | List per-feed item counts, collection times and the lifetime limit. |
| `GET /api/search?domain=streams&provider=youtube&q=PokerStars` | Return matching source records without generation. Optional filters include `topic` and `mature`. |
| `POST /api/ask` | Pass a question and optional filters as above. Each returned quote has a numbered source in the same order. |
| `DELETE /api/streams` | Clear all in-memory feed snapshots. Stop the refresh loop first to keep them empty. Imported captions remain intact. |

The engine's `RIVERSCOPE_COLLECTOR` setting is `local` by default (loopback port 8080). Compose uses `compose` for its Go container. The optional `hosted` setting uses the RiverScope collector on Render. It receives only the selected provider and topic. Questions, captions and model prompts stay local.

## What the evidence means

| Source | Searchable material | Freshness and citation |
| --- | --- | --- |
| Kick | Channel, title, topic and language when available | Start time when available. A link opens the channel, which may later show another stream. |
| YouTube | Channel, title and up to 2,000 characters from the publisher's description when available | Publication date and a video link. An Atom publication does not establish live status. |
| Imported subtitles and [encoder speech](speech-live.md) | Recognized speech or subtitle text, recording title and channel | Start and end times. YouTube links include the start time. Kick replay links under `/CHANNEL/videos/UUID` request a seek using `?t=SECONDS`. |

The collector samples up to 24 streams per selection. Queries filter the source, topic, age restrictions, language and live status before presenting results. FTS5 uses prefix terms and BM25 within each feed. Channel matches have the highest weight. A model answer stays within one provider. Metadata cannot establish what a speaker said. Requests for spoken content require the caption index.

Remote text is untrusted. For hosted feeds, Qwen generates a short sentence with citations in Russian or English. A grammar limits phrasing and permits only references to retrieved documents. Python independently checks the generated text, resolves the channel names from the feed, renumbers citations and attaches the original excerpts. Archive and local inference instead use a JSON schema for evidence indices. Invalid model output or a stopped model produces `retrieved record`. No matches produce `no evidence`. Successful public inference reports `hosted model · cited` on feeds or `hosted model · extractive` on the archive. Model output cannot create URLs, amounts or dialogue.

## Disconnect and verify

1. Refresh one selection and inspect `GET /api/streams`. Record its `fetched_at`.
2. Keep FastAPI and llama.cpp running, stop the refresh worker, then take the collector offline. Repeat the question. Only loopback model inference is needed. Refreshing the same feed returns `offline: true` with the original timestamp.
3. A successful refresh replaces the entire selection, including removals. Invalid or older payloads cannot replace a newer snapshot. The in-memory index expires at most 24 hours after collection, including time spent offline. Restarting the Python process clears it. Use a single FastAPI worker for this local deployment.
4. Run `python -m pytest -q tests/test_streams.py tests/test_sync.py tests/test_captions.py` for deterministic checks of outages, expiry, duplicate delivery, timecodes and model output validation.

## Import a recording you control

Use UTF-8 WebVTT or SRT exported by a creator who authorizes local indexing. Set the variables to the real recording URL, title and channel. Run the command on the host with the same data directory mounted by the engine.

```sh
python -m riverscope.captions ./recording.vtt --rights-confirmed \
  --provider youtube --topic cs2 --source "$VIDEO_URL" \
  --title "$VIDEO_TITLE" --channel "$CHANNEL_NAME"
```

Supported source formats include `https://www.youtube.com/watch?v=VIDEO_ID`, `https://kick.com/CHANNEL/videos/UUID` and `https://kick.com/video/UUID`. Use `--mature` for age-restricted recordings. Questions such as `Субтитры YouTube Mirage` can now be answered after a restart without the external feed. Subtitles stay under `data/captions.sqlite3`, outside the public site and Git.

The Kick player may ignore `?t=`. In that case use the numeric time range displayed next to the citation. Legacy Kick URLs under `/video/UUID` open without a seek parameter. [Kick replays expire](https://help.kick.com/en/articles/7112432-kick-vods-stream-replays).

Imports merge adjacent cues across gaps of at most three seconds into passages of up to 40 seconds and 600 characters. Reimporting a recording replaces its passages in a single transaction. A malformed cue rolls the transaction back. To remove that recording, run `python -m riverscope.captions --delete --provider youtube --source "$VIDEO_URL"`.

## Data handling

The feed collector does not capture video, audio or chat. No platform data is used for training. The service keeps no historical feed archive. Authorized subtitles and transcripts from [separately supplied audio](speech-live.md) can be indexed persistently in the local archive. Review [Kick developer terms](https://dev.kick.com/terms-of-service) and [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies) before operating your own deployment.
