# PostgreSQL artifact ledger

The ledger verifies a local [Go collector](https://github.com/troyanoff97/riverscope-collector) download before recording its provenance. Keep the original file beside its JSON manifest in a private archive directory. The ledger makes no requests to the source and stores only metadata.

## Import and inspect

Run from the engine repository with the Python environment active and PostgreSQL running. Set `DATABASE_URL` through your environment or use the standard `PGHOST`, `PGPORT`, `PGDATABASE` and `PGUSER` settings. The importer needs permission to create tables in the selected schema and read and update them.

```sh
python -m riverscope.ledger data/pgcb data/casino-audio.zip.json --stats web/data
python -m riverscope.ledger data/cs2rb.zip.json
python -m riverscope.ledger
```

Supply only the files you have. Each input can be a single manifest or a directory containing manifests. Directory scans cover the immediate children in filename order and skip unfinished `*.part.json` files. The last command reads the summary without importing anything.

The optional `--stats` argument reads the available `poker.json`, `casino.json` and `cs2.json` exports. Only the latest counts, duration and processing timestamp per dataset enter `riverscope_exports`. The importer ignores all platform feeds, example records and extra fields. Export counts describe the offline jobs independently of which source files have entered the ledger.

## Verification and recovery

For a file named `report.xlsx`, the manifest must be `report.xlsx.json` and its `path` must be `report.xlsx`. Both must be regular files. The importer rejects symlinks, directories in the filename, missing time zones, credentials in URLs and query strings other than `download=1`. It accepts public HTTPS links on `gamingcontrolboard.pa.gov`, `opengameart.org`, `zenodo.org` and `upload.wikimedia.org`.

The importer checks the byte count, streams the file through SHA-256 and compares the result with the manifest. This detects corruption after download. When a publisher provides a digest, also pass it to `collector fetch -sha256` to verify the original download.

Each verified file commits separately. If a download is corrupt or a process stops, earlier commits survive. Restore the file and manifest from a trusted source and repeat the same command. A replay verifies the bytes again. The primary key on `riverscope_artifacts` combines URL and digest, so a retry leaves the counts unchanged. A different digest for the same URL creates a revision. The latest fetch timestamp determines which version contributes to the current byte count.

## Public summary

A synchronous FastAPI handler can call `riverscope.ledger.summary(dsn)` with a read-only database role after the initial import. It returns counters and offline statistics only. Keep connection errors and credentials private. For example, one source URL with two distinct verified versions and no imported exports yields the following shape.

```json
{"files": 1, "versions": 2, "revisions": 1, "bytes": 16384, "stats": {}}
```

Each dataset in `stats` contains `rows`, `unique`, `duplicates`, `rejected`, `bytes`, `seconds` and UTC `processed_at`. The top-level `bytes` measures the current file for each verified URL. The individual dataset byte counts come directly from their jobs.

## Tests

Use a disposable local test database with permission to create schemas. Each integration test creates and drops its own isolated schema.

```sh
RIVERSCOPE_TEST_DSN='dbname=riverscope_test' python -m pytest -q tests/test_ledger.py
```

Without `RIVERSCOPE_TEST_DSN`, pytest runs the manifest checks and skips the database tests.
