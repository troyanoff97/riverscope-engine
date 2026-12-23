# Round data, monthly gaming reports and multimedia

Run these commands from the engine repository with its Python environment active and the [Go collector](https://github.com/troyanoff97/riverscope-collector) binary on your PATH. Keep the archives, extracted tables and download manifests outside the public web directory.

## Counter-Strike 2

William Bishop released [CS2RB v1.0](https://doi.org/10.5281/zenodo.22970589) with the study [Aggregate and Individual-Player Models for Round-Win Prediction in Counter-Strike 2](https://github.com/williambishop-research/cs2rb). The [data license](https://github.com/williambishop-research/cs2rb/blob/main/LICENSE-DATA.md) is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). RiverScope groups observations by round, selects situations, projects positions onto a common scale for each map, and calculates counts.

### Rebuild the index and examples

Reserve about 3 GB for the ZIP, Parquet files and index. The main release covers 22 January through 18 August 2026. The separate evaluation set is excluded.

```sh
collector fetch -source cs2rb \
  -url 'https://zenodo.org/records/22970589/files/cs2rb_v1_data.zip?download=1' \
  -out data/cs2rb.zip \
  -sha256 5b3cd59a9c3c2347470e3ab904b9f37fa98ee358a519d63c3158bdf6982f8fa7
python -m riverscope.cs2 --archive data/cs2rb.zip --directory data/cs2 --output web/data/cs2.json
```

The importer checks the archive digest and verifies each extracted file against the publisher's SHA-256 list. A repeat run reuses verified files. DuckDB processes one map at a time, with one worker and a 384 MB database memory limit. The process also uses memory for Python, Parquet decoding and the operating system.

The importer checks distinct observation ticks per round and reconciles each round's identifiers, outcome and sample count against `rounds.parquet`. Any disagreement aborts publication. Of the 273,160 round metadata rows, 107 contain no eligible samples. The remaining **273,053 rounds** account for **4,768,984 observations** from 12,742 map recordings across 5,725 matches. A match can include multiple maps.

### What a search means

```python
from riverscope.cs2 import search_rounds

rounds = search_rounds("data/cs2", "Mirage 1v3", limit=4)
example = search_rounds("data/cs2", "mirage-9159-24")[0]
print(example["frames"][example["start"]], example["winner"])
```

A 1v3 win means at least one sampled instant had a single living player on the side that ultimately won and three living opponents. The round outcome can follow a defuse, explosion or timeout. This count does not establish three individual eliminations. Each qualifying round contributes once, even if the situation lasts several observations. The import found **2,017 such wins**, including 332 on Mirage. Local search accepts ratios from 1v1 through 1v5. The web export contains four selected 1v3 wins per map, favoring legible opening positions and rounds that show the transition through 1v2 and 1v1.

In `mirage-9159-24`, one T player faced three CT players 55 seconds after play began. The T side won on a bomb explosion. The [dataset card](https://github.com/williambishop-research/cs2rb/blob/main/DATASET_CARD.md) describes sampling gaps, uncertain plant flags, and anonymization. The last observation can precede the decisive event. Player slots reorder between samples. No player identity, continuous trajectory, or link to a specific broadcast can be inferred from this export.

Frames use seconds since the estimated end of freeze time. Each side has a list of living players in `[x, y, health]` format. A uniform scale preserves proportions in the 0–100 drawing area, with Y increasing downward. The projection omits height, so positions on different floors can overlap. Site coordinates are estimates provided by CS2RB.

## Pennsylvania online gaming

The [Pennsylvania Gaming Control Board](https://gamingcontrolboard.pa.gov/taxonomy/term/55) publishes its interactive gaming reports by fiscal year. RiverScope extracts statewide totals in US dollars for online slots, banking table games and poker rake plus tournament fees. The combined total is the sum of these three categories. Wagering volume and taxes are separate measures.

```sh
python -m riverscope.casino --collector collector --cache data/pgcb --output web/data/casino.json
python -m riverscope.casino --cache data/pgcb --offline --output web/data/casino.json
```

The first command discovers every fiscal report, retrieves its PDF and spreadsheet, and checks the files against the collector manifests. The second verifies and reprocesses that local cache without network access. Each month links to both source documents. The `sources` object records the retrieval time, byte count and SHA-256 of each response.

- Spreadsheet column headers determine the dates. A reused worksheet title can refer to the wrong fiscal year.
- The PDF parser follows the grand total section across page breaks and repeated six-month headers. It excludes the final fiscal-year column.
- Spreadsheet amounts retain cents. The PDF rounds each category to whole dollars. The importer uses decimal half-up rounding for comparison and records any disagreement in `pdf_differences`. A discrepancy marks that month unverified. Missing periods, repeated months, and incomplete category sets stop the export.
- Unpublished months have zeroes in all three categories. A month with zero poker revenue and positive slot or table revenue stays in the series.
- When a new workbook revises a previously exported value, the importer replaces that month and records both amounts and file URLs in `revisions`. Reprocessing the same files leaves the history unchanged.

The December 2026 collection contains eight pairs of reports, 89 published months from July 2019 through November 2026, and 267 category comparisons. All 267 matched at the PDF's precision. For November 2026 the [spreadsheet](https://gamingcontrolboard.pa.gov/sites/default/files/2026-12/FY26-27%20Monthly%20Interactive%20Gaming%20Report%20Summary.xlsx) and [PDF, page 4](https://gamingcontrolboard.pa.gov/sites/default/files/2026-12/FY26-27%20Monthly%20Interactive%20Gaming%20Report%20Summary.pdf#page=4) support a combined total of **$268,824,732.41** using the unrounded components.

## Multimedia

All three sources carry a [CC0 1.0 dedication](https://creativecommons.org/publicdomain/zero/1.0/).

| Work | Creator | Observed content |
| --- | --- | --- |
| [Riffle shuffle](https://commons.wikimedia.org/wiki/File:Riffle_shuffle.gif) | Casint | 480 × 480 GIF, 75 frames |
| [Pile of Poker Chips](https://commons.wikimedia.org/wiki/File:Pile_of_Poker_Chips.jpg) | Julian Lupyan | 6,000 × 4,000 JPEG |
| [Casino Audio 1.1](https://kenney.nl/assets/casino-audio) | Kenney Vleugels | 54 Ogg Vorbis effects |

Kenney's catalog lists 50 files. The [OpenGameArt archive](https://opengameart.org/sites/default/files/kenney_casino-audio.zip) contains 54 distinct effects under `Audio/` and a CC0 license file. The count excludes the separate preview.

```sh
python -m riverscope.media --collector collector --cache data/media --output web/data/media.json
python -m riverscope.media --cache data/media --offline --output web/data/media.json
```

The importer checks SHA-256 against pinned content and collector receipts, decodes every image frame with Pillow and reads each sound effect to check ZIP integrity, Ogg and Vorbis headers and content hashes. It does not decode audio samples. The public index contains metadata only. The audio row reports the MIME type and count of the effects, with the byte length and SHA-256 of the downloaded ZIP. The three downloads total 35,170,129 bytes. Timing covers verification and indexing after download.

## Verify locally

```sh
python -m pytest -q tests/test_cs2.py tests/test_casino.py tests/test_media.py
```

The tests use small local fixtures for checksum failures, cache repair, repeated ticks, outcome filtering, replay coordinates, page breaks, mismatched values, a revised month, modified image bytes and invalid audio headers. The real-data runs also check the publisher totals and each published month.

Each JSON export includes the processing time, UTC timestamp and byte count. CS2 counts the ZIP bytes and times verification, extraction or reuse, indexing and selection. PGCB counts the HTML, PDF and XLSX bytes and times parsing and reconciliation after retrieval. Counts refer to snapshots for CS2 and populated months for PGCB. A malformed source aborts the run before replacing the public JSON. HTTP throughput must be measured separately.
