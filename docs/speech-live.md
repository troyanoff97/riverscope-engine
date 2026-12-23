# Speech from an encoder you control

Run this optional worker on a persistent host beside the [local RiverScope API](stream-rag.md#reproduce-a-local-run). It reads a separate audio feed supplied by the broadcaster. The public Render demo does not run this worker or capture arbitrary live channels. The YouTube or Kick URL identifies the recording for citations. The worker never fetches media from that URL.

## Feed the worker

Use one private directory and one worker per recording. Have the encoder close each uncompressed PCM WAV file under a temporary name, then rename it on the same filesystem. A file's name gives its **start time in whole seconds** on the recording's timeline. For example, the first three 30-second chunks are `0.wav`, `30.wav` and `60.wav`. A missing file leaves a gap. Keep offsets immutable and intervals disjoint. The worker accepts up to five minutes and 64 MiB per file. Use mono 16 kHz PCM for speech.

Use a recording URL that matches the source timeline. For Kick, buffer the files until the replay URL is known. A channel URL alone cannot identify a moment in a replay. Platform cuts, adverts or a missing introduction can shift playback relative to the encoder. Check alignment before sharing timestamps.

## Index and ask

Install the optional dependencies on the worker. Point `RIVERSCOPE_DATA` at the same writable directory used by the local API. Set `VIDEO_URL`, `VIDEO_TITLE` and `CHANNEL_NAME` to the recording details. Use `--rights-confirmed` only when authorized to transcribe and index the audio.

```sh
python -m pip install -r requirements-asr.txt
export RIVERSCOPE_DATA="$PWD/data"
mkdir -p "$RIVERSCOPE_DATA/incoming/match"
python -m riverscope.speech_live "$RIVERSCOPE_DATA/incoming/match" \
  --provider youtube --source "$VIDEO_URL" --topic cs2 \
  --title "$VIDEO_TITLE" --channel "$CHANNEL_NAME" \
  --rights-confirmed --language ru
```

For Kick use `--provider kick --source "$KICK_VOD_URL"` with a [supported recording URL](stream-rag.md#import-a-recording-you-control). Topics are `cs2`, `poker` and `casino`. Pass `--mature` for adult material. Casino results always require age confirmation. Omit `--language` to detect the language separately for each chunk. The first pending chunk loads Whisper small. For offline use set `RIVERSCOPE_WHISPER` to an existing local faster-whisper model directory.

In a second terminal, ask about a word actually spoken in the recording.

```sh
curl -fsS http://127.0.0.1:8000/api/ask -H 'Content-Type: application/json' \
  -d '{"domain":"streams","provider":"youtube","topic":"cs2","question":"Субтитры YouTube Mirage"}'
```

Each match includes recognized text and a start and end time. Whisper can miss speech or mishear names, especially at chunk boundaries. Check important quotes against the recording.

## Recovery and deletion

Every five seconds after a scan, the worker checks for new files. Each completed offset and its searchable passages commit together in `captions.sqlite3`, including a checkpoint for silence. Failed chunks are retried. Other offsets can finish first. Use `--once` for a single scan with a nonzero exit on failure. Restarting with the same details skips committed offsets.

The worker leaves source audio untouched. Remove processed files according to your retention policy. Stop the worker and clear the spool before [deleting or replacing the transcript](stream-rag.md#import-a-recording-you-control). Deleting the recording also removes its checkpoints. Reusing the original spool will index those files again.
