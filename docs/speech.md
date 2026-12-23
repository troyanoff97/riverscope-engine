# Search speech by timestamp

[Poker final table · WPT](https://troyanoff97.github.io/riverscope-engine/#speech/wpt) · [Casino development](https://troyanoff97.github.io/riverscope-engine/#speech/casino) · [Web games](https://troyanoff97.github.io/riverscope-engine/#speech)

A question addresses one recording. For example, ask **Сколько экранов у игрового автомата?** after confirming your age. The cited passage starts at 04:50.65. The in-page player seeks in the publisher's MP3. On YouTube the link requests the preceding whole second. The edit on each platform may differ. The timestamp reference is the MP3.

## WPT Rolling Thunder 2018

The [WPT broadcast announcement](https://www.worldpokertour.com/live-update/ping-lie-leads-the-wpt-rolling-thunder-final-table-main-tour-wpt-rolling-thunder-season-2017-2018-3-500020000-40000) names the commentators Dave Farra and Tyler Patterson. The demo uses a 447.521-second excerpt of Ian Steinman against Joe McKeehen, published on the official World Poker Tour YouTube channel. All offsets are relative to this excerpt. This is an archive. No current poker table is being monitored.

The publisher's [CC BY 3.0 release was verified on Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Incredibly_Unbelievable_Fold_on_the_World_Poker_Tour.webm#Licensing) on 12 February 2020. The build reads the audio track from that specific SHA-256-pinned WebM. The reviewed file has no embedded license tag. The browser plays the same video from Wikimedia after the age prompt. The clip remains on the source server. The rights review is specific to this copy.

Whisper and OPUS-MT produced a draft. The 51 published passages exclude the opening promotion, condense speech and repetitions, and include edits to timing, names and poker terminology. The translation sometimes identifies a player referred to by a pronoun or explains a term such as Broadway. The two subtitle tracks, player and Qwen evidence all use these same intervals. Review the original audio before quoting.

```sh
curl -fsS https://riverscope-collector.onrender.com/v1/ask -H 'Content-Type: application/json' \
  -d '{"domain":"speech","recording":"wpt","question":"Кто собрал стрит на ривере?","locale":"ru","mature":true}'
```

The source should begin at 163.25 seconds. Try **Когда он сбросил карты?** for the reaction at 424.94 seconds. On the site select **Смотреть** to seek in the clip. The external YouTube URL rounds down to a whole second.

## Attribution

| Recording and author | Source | License for the transcript and translation |
| --- | --- | --- |
| World Poker Tour, Incredibly Unbelievable Fold on the World Poker Tour | [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:Incredibly_Unbelievable_Fold_on_the_World_Poker_Tour.webm) · [YouTube](https://www.youtube.com/watch?v=InFMhKlDIxU) | [CC BY 3.0](https://creativecommons.org/licenses/by/3.0/) |
| Tim Stoddard, [Developing Games for the Casino/Gaming Industry](https://www.emfcamp.org/schedule/2018/130), Electromagnetic Field 2018 | [Original](https://media.ccc.de/v/emf2018-130-developing-games-for-the-casino-gaming-industry) · [YouTube](https://www.youtube.com/watch?v=k1LUixPsHJM) | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/) |
| Luca Leonardi, One Does Not Simply Ship Web Games with Godot (Yet), GodotFest 2025 | [Original](https://media.ccc.de/v/godotfest2025-one-does-not-simply-ship-web-games-with-godot-yet) · [YouTube](https://www.youtube.com/watch?v=aacG82v4yyI) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |

The MP3 files carry the license URLs in their copyright tags. [Source manifest](speech-sources.json) lists the audio locations and SHA-256 digests. RiverScope adapted each recording into timed English text, added Russian translations and edited selected words, translations and boundaries. Edited passages carry `edited: true`. Licenses apply separately to each recording's derived data. The authors and event organizers have not endorsed this project.

## Build and review

The [speech build](https://github.com/troyanoff97/riverscope-engine/actions/workflows/speech.yml) runs CPU jobs on GitHub-hosted Linux runners. It produces review artifacts. It does not publish changes by itself. Use Python 3.12 to reproduce one draft.

```sh
python -m pip install -r requirements-asr.txt
python -m riverscope.transcribe casino --output build
python -m riverscope.translate_speech build/casino.json
```

[Whisper small](https://huggingface.co/Systran/faster-whisper-small) runs through [faster-whisper](https://github.com/SYSTRAN/faster-whisper) with speech detection and word timestamps. [OPUS-MT](https://huggingface.co/Helsinki-NLP/opus-mt-en-ru) uses a [quantized CTranslate2 conversion](https://huggingface.co/ordois/opus-mt-en-ru-ctranslate2-int8). Audio files and models are temporary build inputs. The collector image only includes the reviewed text and timings. The two heavy models never run on the serving instance.

Compare draft segments against the original audio before committing an updated snapshot under `web/data/speech/`. Alignment, segmentation, names, numbers and translations can vary. Keep attribution and review edits when updating. Pin the reviewed engine commit and its archive digest in the collector Dockerfile to serve the matching search corpus.

## Ask the deployed model

```sh
curl -fsS https://riverscope-collector.onrender.com/v1/ask \
  -H 'Content-Type: application/json' \
  -d '{"domain":"speech","recording":"godot","locale":"ru","question":"Что говорили про память?"}'
```

The server validates the recording and age flag before loading text. Both the casino and WPT recordings require `mature: true`. This is a presentation and query filter. Public, licensed JSON assets are accessible independently. SQLite FTS5 searches original words and translations in the chosen recording. Qwen selects among up to three matches. The server returns source text, translation, time interval and a link. No lexical match gives an empty answer. A model timeout or invalid selection returns index matches marked as retrieval only.

Live metadata from Kick and YouTube stays separate. A channel's presence in the directory gives no access to its audio. For permissioned live inputs, see [the incremental encoder worker](speech-live.md).
