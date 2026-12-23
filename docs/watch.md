# Live poker and casino speech

[Open the monitor](https://troyanoff97.github.io/riverscope-engine/#speech/watch) · [Current counts](https://riverscope-collector.onrender.com/v1/watch) · [Scheduled checks](https://github.com/troyanoff97/riverscope-collector/actions/workflows/refresh.yml)

The monitor searches four public directories on YouTube and Kick. **Live** counts distinct live URLs per topic in the current sample. **CC** counts YouTube videos with a verified Creative Commons label. Kick provides no corresponding field. **Approved** counts matching broadcaster permissions and separate audio sources declared at the last scan. A permission can expire before the next scan. Connecting, transcribing and retrying are distinct states. An ellipsis means a search is pending. The worker can use the CC results even if the main YouTube query fails.

When a source qualifies, confirm you are 18 or older. After the first phrase, ask **Что прозвучало последним?**, **What was said most recently?**, an English keyword, or a Russian term such as **ривер**. Match the citation to the UTC interval in the transcript. A link opens the current platform broadcast. Player latency and DVR support vary. If there is no approved source, try the [licensed WPT archive](https://troyanoff97.github.io/riverscope-engine/#speech/wpt) or [live weather radio](live-radio.md). Neither contributes to these counts.

## How a broadcaster can participate

YouTube and Kick supply metadata. RiverScope never records the platform player. Neither a public URL, an open license on a background song nor [YouTube's license field](https://developers.google.com/youtube/data/reference/rest/v3/videos#status.license) supplies an authorized audio connection. See the [YouTube API developer policies](https://developers.google.com/youtube/terms/developer-policies) and [Kick API schema](https://api.kick.com/swagger/doc.json).

Publish an English audio simulcast you have the rights to share. Include **one** of the following references in the live title on Kick or YouTube, or in the first 2,000 characters of the YouTube description. The stream must appear in the sampled topic. Documents and MP3 must use the same public HTTPS origin. No access tokens, redirects, user information, URL parameters or nonstandard ports. The server checks public IPv4, TLS, media type and size. Never put private credentials in metadata or documents.

### Existing public RSS feed

A standalone link such as `https://media.example.com/poker.xml` works without a RiverScope marker. The reader accepts paths ending in `.xml`, `.rss`, `/rss` or `/feed`. Use UTF-8 RSS 2.0 up to 512 KiB with an English language tag, title, author credit and a [Podcasting 2.0 liveItem](https://podcasting2.org/docs/podcast-namespace/tags/live-item). The item must be live, have a unique match via `podcast:contentLink` to the exact platform URL, start within five minutes of the API start and have no elapsed end time. Provide one `audio/mpeg` enclosure. A change of GUID starts a new transcript.

The supported [license identifiers](https://podcasting2.org/docs/podcast-namespace/tags/license) are [CC-BY-4.0](https://creativecommons.org/licenses/by/4.0/) and [CC0-1.0](https://creativecommons.org/publicdomain/zero/1.0/), declared at channel or live item level. Missing or conflicting declarations are rejected. The page credits the source, links the audio and license, and labels the excerpts as automated transcriptions. This is a check of the publisher's statements. The worker cannot independently verify ownership or compare audio with a platform player.

### Explicit permission for a single broadcast

Alternatively add `[RiverScope:media.example.com]` or a standalone `https://media.example.com/.well-known/riverscope.json`. Publish that JSON file at the named origin, with `application/json` and a maximum size of 8 KiB. The following is a placeholder example. Replace the identifiers, expiry and audio path. Set the booleans to true only if you hold the necessary rights, supply the same live audio and permit RiverScope to transcribe it, index it and show the resulting text and quotations publicly.

```json
{
  "provider": "youtube",
  "channel_id": "UCaaaaaaaaaaaaaaaaaaaaaa",
  "broadcast_id": "example1234",
  "language": "en",
  "rights_holder": true,
  "simulcast": true,
  "transcribe": true,
  "public_quotes": true,
  "audio_path": "/live.mp3",
  "expires_at": "2026-12-23T21:00:00Z"
}
```

Use the exact `channel_id` and `broadcast_id` strings reported by the collector. For YouTube these identify the channel and live video. For `kick` they are the numeric broadcaster ID as a string and the current session UUID. A channel name or a reused Kick URL alone cannot authorize a new session. The expiry must be in the next 24 hours. To stop collection, remove the file or withdraw consent. Changes take effect at recheck, and a short lease also expires without a successful renewal. Already viewed quotations cannot be recalled.

## Operation and limits

- The [Go collector](https://github.com/troyanoff97/riverscope-collector) retrieves up to 24 entries per directory, including channel uploads in the main YouTube feed. A separate search for CC videos shares the YouTube budget. The Python monitor merges overlaps and ignores uploads, missing start times and stale sources. Kick status is cached for 90 seconds and YouTube status for five minutes.
- GitHub Actions schedules collection every ten minutes. It requests wider YouTube discovery hourly and separate CC discovery every six hours. While awake, the server also checks the directories roughly every 90 seconds without triggering additional search calls. It checks up to four publisher documents per pass, rotating candidates and prioritizing the current stream. One game audio slot is available. A failing connection backs off and can yield to another approved broadcast.
- The monitor stops publishing on a failed renewal, loss of the live listing or expiry. The lease lasts at most 180 seconds, capped by the publisher expiry and a six-minute freshness bound on platform data. Switching source or losing permission clears that transcript. Neither the model nor the visitor can submit arbitrary audio URLs.
- The server shares the [English Zipformer model](live-radio.md) with radio, using separate decoder states and isolated SQLite FTS5 indexes. It takes about 12 seconds of audio plus buffering per update. The sliding text window is 15 minutes. Raw audio is never archived. Qwen selects from up to three passages. Invalid selections fall back to labeled search results. An unmatched query returns no evidence. Recognition errors are possible.
- [Free Render instances](https://render.com/docs/free) can sleep. [Scheduled jobs](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule) can be delayed or dropped and can stop after 60 days without repository activity. Restarts clear memory. Short broadcasts, unlisted channels, unsupported licenses, feeds or languages can be missed.

## Verify the API

```sh
base=https://riverscope-collector.onrender.com
curl -fsS "$base/v1/watch" | jq .
# Only for adults who choose to view the live text.
id=$(curl -fsS "$base/v1/watch/speech" -H 'Content-Type: application/json' \
  -d '{"mature":true}' | jq -r '.stream.id // empty')
if [ -n "$id" ]; then
  curl -fsS "$base/v1/ask" -H 'Content-Type: application/json' \
    -d "$(jq -nc --arg id "$id" '{domain:"watch",stream_id:$id,mature:true,question:"Что прозвучало последним?"}')" \
    | jq '{mode,answer,sources}'
fi
```

For a deterministic offline check with simulated platform and publisher responses, run `python -m pytest tests/test_watch.py tests/test_publisher.py tests/test_radio.py`. These checks cover discovery, attribution, time bounds, consent, network controls, recovery and revocation while generating an answer.

## WildsBet example

[Ask about the WildsBet stream](https://troyanoff97.github.io/riverscope-engine/#speech/wildsbet) after confirming age 18+. The example uses two separate sources of evidence.

- **Observed events.** Seven manually written bilingual notes describe what was visible between 14:57:25 and 14:58:03 UTC on 23 December 2026. The channel was broadcasting prerecorded demo gameplay. These are viewer clock times, subject to player delay. Clicking a citation highlights the corresponding note. Questions about speech return no speech evidence. No media, frames or audio track are saved in the project.
- **Platform status.** When asked for the start time, the server checks the current CC listing for the matching video URL, broadcast ID, channel ID and verified live status. If the listing disappears or ages out, the server withholds the status answer. Notes remain available as historical observations.

Credited source: [WildsBet, LIVE Slot & Casino Stream 24/7, Massive Bonus Compilations & Big Wins](https://www.youtube.com/watch?v=JcPFo0ikwEY). The YouTube API reported [Creative Commons Attribution](https://support.google.com/youtube/answer/2797468) at observation time. The descriptions, translations and observation timestamps were added by RiverScope. The creator has no implied association with the project. Under the [YouTube developer policies](https://developers.google.com/youtube/terms/developer-policies), the API client does not separate the audio from the YouTube player. [Caption downloads](https://developers.google.com/youtube/v3/docs/captions/download) require edit permissions.

```sh
curl -fsS https://riverscope-collector.onrender.com/v1/ask -H 'Content-Type: application/json' \
  -d '{"domain":"speech","recording":"wildsbet","mature":true,"question":"Когда сменилась игра?"}' \
  | jq '.sources[] | {kind, observed_at, translation, source}'
```
