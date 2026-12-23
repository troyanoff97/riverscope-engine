# From a livestream listing to a cited answer

[Try the browser search](https://troyanoff97.github.io/riverscope-engine/#live) · [Go feed contract](https://github.com/troyanoff97/riverscope-collector#live-discovery) · [Start the local model](../README.md#offline-answers-with-sources)

The public website searches one feed in the current tab. A question stays in that tab. The local edition uses SQLite FTS5 retrieval and a local language model to select evidence from up to three candidates. It works with a CPU and a small GGUF model.

```mermaid
flowchart LR
    K[Kick API] --> G[Go collector]
    Y[YouTube channel feeds] --> G
    G -->|Current selection| P[Public browser search]
    G -->|Validated snapshots| S[(In-memory FTS5)]
    V[Owned VTT or SRT] --> C[(Local caption index)]
    S --> R[Filtered retrieval]
    C --> R
    R --> Q[Local Qwen]
    Q -->|Evidence indices| A[Python validation]
    R -->|Original passages| A
    A --> UI[Quotes and source links]
```

## Reproduce a run

Start Compose with the model profile as described in the README. The local Go service uses your own Kick application credentials. The two YouTube channel feeds work without a key. A missing provider does not block the other.

Open [Streams](http://127.0.0.1:8000/#live), choose Kick and CS2 and ask `Кто сейчас в эфире?`. Switch to YouTube and Poker and ask `Что опубликовал PokerStars?`. The UI requests a refresh when you open a feed or change the selection. Questions query the existing index without fetching a new feed.

To populate both topics for both providers outside the browser, run the following from the Python environment on the host.

```sh
python -m riverscope.sync --port 8000 --once
curl -fsS http://127.0.0.1:8000/api/streams
curl -fsS http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"domain":"streams","provider":"kick","topic":"cs2","question":"Кто стримит на русском?"}'
```

Omit `--once` for a foreground refresh loop. One worker per provider requests CS2 and poker every five minutes for Kick and every fifteen minutes for YouTube. Failed topics get two bounded retries. No background request selects casino. Stop the worker with Ctrl+C. `--once` exits with code 1 for a partial refresh and leaves successful indexes available. Each worker sends requests only to the local FastAPI port.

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
| Imported subtitles | Text of adjacent cues, recording title and channel | Start and end time. YouTube links seek to the start. Kick links open the recording with an explicit time range shown separately. |

The collector samples up to 24 streams per selection. Queries filter the source, topic, age restrictions, language and live status before presenting results. FTS5 uses prefix terms and BM25 within each feed. Channel matches have the highest weight. A model answer stays within one provider. Metadata cannot establish what a speaker said. Requests for spoken content require the caption index.

Remote text is untrusted. The local model returns only evidence indices under a JSON schema. Python checks every index, then retrieves the exact passages and constructs source references. Invalid model output or a stopped model produces `retrieved record`. No matches produce `no evidence`. The public site labels its own browser retrieval separately.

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

Imports merge adjacent cues across gaps of at most three seconds into passages of up to 40 seconds and 600 characters. Reimporting a recording replaces its passages in a single transaction. A malformed cue rolls the transaction back. To remove that recording, run `python -m riverscope.captions --delete --provider youtube --source "$VIDEO_URL"`.

## Data handling

No video, audio or chat is captured by this feature. No platform data is used for training. The service keeps no historical feed archive. Only authorized, separately supplied caption files use persistent local indexing. Review [Kick developer terms](https://dev.kick.com/terms-of-service) and [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies) before operating your own deployment.
