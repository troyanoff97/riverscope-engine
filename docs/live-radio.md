# Asking questions during a live broadcast

Open [RiverScope live speech](https://troyanoff97.github.io/riverscope-engine/#speech/live) and wait for the first passage. Ask **Что прозвучало последним?** or copy an English word from the transcript. Compare the quotation, receiver and UTC interval with the right-hand column. Look for the next passage without refreshing the page.

## Source and rights

The synthetic English speech comes from the US [National Weather Service, NOAA Weather Radio](https://www.weather.gov/nwr/). [Bemidji WX](https://bemidjiwx.org/) publishes low-bandwidth audio links for monitoring and lists the accompanying [YouTube broadcasts](https://bemidjiwx.org/youtube-livestreams.php). The preferred receiver is [WWG98 in Park Rapids](https://bemidjiwx.org/youtube-livestreams.php#wwg98). Only the radio connection supplies audio. The YouTube Data API verifies live status and provides the public watch link. No player audio, session cookies or third-party transcription API are used.

[NOAA's reuse guidance](https://www.noaa.gov/office-education/outreach-communication/faq) covers NOAA-produced content. It does not grant rights to third-party material, logos, video overlays or unrelated channels. RiverScope is an independent technical demonstration. Neither NOAA nor the station endorses it. Recognition errors, missing words and delays are possible. Use [weather.gov](https://www.weather.gov/) for official information.

## Runtime

1. The [Go collector](https://github.com/troyanoff97/riverscope-collector/blob/main/cmd/collector/radio.go) checks three known video IDs together, including receiver, channel, age restriction, actual start and end. It caches success for three minutes. The Python worker only accepts WWG98, WWF83 or WXM99 on a fixed HTTPS host. A missing verification removes the YouTube link. The radio feed can continue independently.
2. One worker in the hosted image decodes MP3 with miniaudio to 16 kHz mono. [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) runs the [English streaming Zipformer 20M](https://huggingface.co/desh2608/icefall-asr-librispeech-pruned-transducer-stateless7-streaming-small) in int8 on one CPU thread. [Model license](https://www.apache.org/licenses/LICENSE-2.0). The collector Dockerfile pins the archive by SHA-256. The model directory is set with `RIVERSCOPE_RADIO_MODEL`. Other installations leave the worker off.
3. Approximately every 12 seconds of sound, SQLite FTS5 indexes a passage in memory. The recognizer keeps the final word until the next block resolves its remaining subwords. The clock uses decoded sample counts, word boundaries and approximate UTC reception time. Buffering, speech boundaries and network delay can shift the corresponding YouTube picture. A watch link opens the live broadcast. It does not promise a DVR seek.
4. Queries are restricted to that station and the last 15 minutes. Common Russian weather terms map to English stems. Questions about the latest speech use the last available passage at request time. For keywords, all retained terms must match a passage. The server passes up to three candidates to Qwen2.5 0.5B, validates the returned evidence IDs, and resolves them to verbatim ASR text. On timeout the UI labels raw search results. An unmatched query produces no evidence.
5. A dropped stream triggers reconnects with capped backoff. Extended silence or excessive lag also restarts the connection. Switching receiver clears the index. Free [Render](https://render.com/docs/free) instances may sleep after inactivity. Wake-up starts with an empty transcript and resumes at the current broadcast. There is no catch-up or audio archive.

## Inspect the deployed pipeline

```sh
base=https://riverscope-collector.onrender.com
curl -fsS "$base/v1/radio/youtube" | jq .
curl -fsS "$base/v1/radio" | jq '{station,status,youtube,latest:.segments[-1]}'
station=$(curl -fsS "$base/v1/radio" | jq -r .station)
curl -fsS "$base/v1/ask" -H 'Content-Type: application/json' \
  -d "$(jq -nc --arg station "$station" '{domain:"radio",station:$station,question:"What was said most recently?"}')" \
  | jq '{mode,answer,sources}'
```

Compare `sources[0].id` and its text with the matching segment in a fresh snapshot. Source IDs include the station and UTC start in milliseconds. The station can change between requests, in which case the previous question returns no evidence. To check recovery and retrieval without a network connection, run `python -m pytest tests/test_radio.py` with the engine's development dependencies installed.

For audio supplied by a broadcaster with permission to index their own game stream, see the [encoder worker](speech-live.md).
