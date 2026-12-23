# Poker archive and verified replays

[Juho Kim’s PHH dataset, v2](https://zenodo.org/records/13997158) combines online hand histories from six rooms in July 2009, 10,000 Pluribus hands, 83 televised hands from the 2023 World Series of Poker Players Championship and five other examples. RiverScope indexes these records locally. The public site includes the 83 tournament replays and aggregate import counts. It excludes online player aliases, tables, private databases and original archives.

## Reproduce the import

Run these commands from the engine repository after installing its Python dependencies and putting the [Go collector](https://github.com/troyanoff97/riverscope-collector) on your PATH. The [small snapshot](https://zenodo.org/records/10796886) exercises the single-hand importer and exports the same televised tournament. It contains 10,088 records and fits in a 4.8 MB ZIP.

```sh
collector fetch -source 'Zenodo PHH v1' \
  -url 'https://zenodo.org/records/10796886/files/poker-hand-histories.zip?download=1' \
  -out data/phh-v1.zip \
  -sha256 bfefe55e138fdffae90859592d765951c0904bcf83691b9f25b3c5c7581e7363
python -m riverscope.poker --archive data/phh-v1.zip \
  --index data/poker-v1.duckdb --web data/poker-preview.json
```

For the full run, retain the compressed source alongside its index to reconstruct individual online hands. The 1.88 GB ZIP contains over 16 GB of uncompressed PHH files. The importer reads one member at a time and never extracts that tree.

```sh
collector fetch -source 'Zenodo PHH v2' \
  -url 'https://zenodo.org/records/13997158/files/poker-hand-histories.zip?download=1' \
  -out data/phh-v2.zip \
  -sha256 dc055180b907d41bdcc7f566fae8ec65af7ea1e0c513392c72569fadbe91eabe
python -m riverscope.poker --archive data/phh-v2.zip \
  --index data/poker.duckdb --web web/data/poker.json
```

Use separate databases for the two versions. The small snapshot's records are already part of v2. Rerun the same command after an interruption. Each transaction commits a batch of about 200,000 hands and its next ZIP member together. The next run verifies the archive SHA-256 before resuming. A checksum mismatch, missing hand or unverified tournament replay prevents publication. Completed exports replace the previous JSON atomically.

## Full run

The [published counters](../web/data/poker.json) come from 108 committed batches on an Apple M1 with 8 GiB of RAM. DuckDB used two threads and a 480 MB memory limit. The batch and deduplication timers totaled 280.678 seconds across the import and collision reconciliation. Download speed depends on the network.

| V2 measure | Count |
| --- | ---: |
| Records scanned | 21,616,175 |
| Distinct hand IDs | 21,615,775 |
| Reused source keys | 147 |
| Additional occurrences retained | 400 |
| Unique hands without a source number | 133 |
| Rejected records | 0 |
| Verified public replays | 83 |

**All 400 additional records remain searchable.** In the iPoker logs, 147 source keys appear more than once. All 400 additional occurrences differ from the first record in time, and 399 also differ in actions. The underlying ZIP remains unchanged. A second scan compared the raw TOML fields of each repeated occurrence to the first record under its key.

For example, searching `ipn-3406831608` returns a five-player hand with a four-chip gross pot and a six-player hand with a 4.50 gross pot. The first keeps its source ID. The other uses `ipn-3406831608-at-14843-445`, where the suffix points to the zero-based ZIP member and section. The `hands` table stores the first occurrence, `repeated` stores the alternatives and the `occurrences` view exposes both. Each ID works with the replay endpoint. Eleven of the additional histories end before settlement. Their replays return the last observed pot and a null winner. The public tournament export requires a complete result for every hand.

The archive labels 8,298,718 records as PokerStars and 3,092,698 as PartyPoker. The [source description](https://zenodo.org/records/13997158) reverses these two totals. The importer uses the room code of each file. An independent check compared the labels against the records' venue fields.

## What the counts measure

- **Rows** counts source hands before deduplication. V2 declares 21,605,687 online hands plus 10,088 other records. A zero-byte Full Tilt Poker file contributes one empty member and zero hands.
- **Unique** counts distinct event or room IDs after parsing. A Pluribus hand number is local to a session, so its key includes the session. If an online hand has no source ID, the importer hashes the section contents without the file-local sequence number. A reused source ID contributes one key to the unique count. The occurrence view retains every record.
- **Rejected** counts unrecognized HandHQ records. The importer checks section boundaries, the variant, the action list and the number of seats. It projects searchable fields from this pinned, line-oriented PHHS export. Each published WSOP replay also undergoes a full PokerKit simulation and reconciliation with its recorded final chip stacks.
- **Seconds** measures active batch ingestion and duplicate detection across committed batches. Network transfer, checksum validation, the final verification of the WSOP games and web export are separate. The unit is elapsed time. It does not measure external API throughput.

## Query locally

```python
from pathlib import Path
from riverscope.poker import replay, search

index = Path("data/poker.duckdb")
archive = Path("data/phh-v2.zip")
print(search(index, "PokerStars river As showdown", limit=3))
print(search(index, "WSOP hand 85"))
print(search(index, "ipn-3406831608"))
final = replay(index, archive, "wsop-85")
print(final["winner"], final["pot"], final["winning_low"])
```

Search accepts source IDs, room names, common variants, board cards such as `As` and stages such as `river`. A result carries its stable hand ID, source URL and concise evidence. The full index preserves a ZIP member and section offset for retrieving an individual record. Unknown cards remain `??`. Unknown stacks are null. For cash games, PokerKit reconstructs gross chip movement before room rake. Treat these as simulations based on the available log. Only the WSOP subset has verified final stacks in the public export.

## Spot check the final

The 83 televised hands are numbered 1–85. The archive omits numbers 19 and 70. The 1,537 frames follow recorded actions, with antes and blinds already posted on the first frame. The last frame shows the pot awarded alongside post-payout stacks.

In hand 85, Brian Rast wins 5,300,000 tournament chips in Razz against Talal Shakerchi. The recorded 750,000 raise on sixth street is capped at the shorter stack. PokerKit 0.7.9 expects the full 1,200,000 fixed-limit raise and refunds the excess when it collects bets. RiverScope displays the effective amount from the log. The call contributes the last 150,000 and the winner’s final stack is 29,700,000. The [event report](https://www.pokernews.com/tours/wsop/2023-wsop/event-43-poker-players-championship/videos/brian-rast-becomes-a-3-time-champ-hall-of-fame-locked-wsop-2-13128.htm) independently identifies the winning low.

## Attribution

Juho Kim, *A Dataset of Poker Hand Histories*, [v1](https://doi.org/10.5281/zenodo.10796886) and [v2](https://doi.org/10.5281/zenodo.13997158), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). RiverScope projects the source records into a searchable index, removes online player names from its output, derives totals and converts tournament logs into replay frames. Event logs supply the actions. Platform videos featured elsewhere on the site have no implied timestamp match.
