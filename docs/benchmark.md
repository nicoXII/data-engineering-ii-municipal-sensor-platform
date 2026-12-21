# Import benchmark

Run from the repository root with the virtual environment active and the local
MongoDB container running. Use the same computer, Docker resource settings and
batch size for each run. Close the dashboard and pause other imports. Record
the Git revision, Mac model, memory and Docker settings with the results.

```bash
git rev-parse --short HEAD
docker compose up -d
BATCH_SIZE=1000 python -m src.benchmark_import --sync-storage
```

On a dedicated local test server, `--sync-storage` asks MongoDB to flush pending
writes to disk across the server without locking it for backup. This happens
after the timed work. Omit the option on a shared server. If the flush is not
available, the CSV shows `synced=False` and allocation may lag behind writes.

| Case | Database | UTC sample | Valid readings | Batches at 1,000 | Warning events |
| --- | --- | --- | ---: | ---: | ---: |
| demo | municipal_bench12_day | 23 Aug 2026 | 1,152 | 2 | 389 |
| city | municipal_bench84_day | 23 Aug 2026 | 8,064 | 9 | 691 |
| summer | municipal_city84_summer | 1 Jul to 31 Aug 2026 | 499,968 | 558 | 49,935 |

The process selects the database for each case independently of the current
`MONGODB_DATABASE`. It refuses targets that already contain collections. Use
a local URI, one benchmark at a time and a different suffix for a fresh trial.
The preflight checks for a 2 GiB free-space buffer when the server reports
filesystem capacity. This is a conservative test setting. Check actual host
and Docker storage separately. No collections are dropped or reset.

```bash
BATCH_SIZE=1000 python -m src.benchmark_import --sync-storage --suffix run2
BATCH_SIZE=1000 python -m src.benchmark_import --sync-storage --case summer --suffix retry1
```

A successful case appends one verified row to `data/processed/benchmark.csv`
or `benchmark_run2.csv` for the first example. Generated CSV files are ignored
by Git. Keep a copy with the evidence. A failed case stops the sequence.
Inspect the printed date and the target database's `batch_runs` before
retrying. Preserve partial data for diagnosis. A fresh run measures initial
loading. Replaying a partial database would measure different work.

## Measurement boundaries

- Each case runs in a separate Python process. The timer wraps the daily
  `load_day` calls including generation, validation, index setup, storage,
  warning detection, tracking and progress output. It excludes process startup,
  preflight, read benchmarks, verification and the optional disk flush.
- Throughput divides validated readings by elapsed seconds. Raw copies and
  warnings do not add to the numerator. The summer import processes one UTC
  day at a time, with eight batches of 1,000 and one of 64 each day.
- Peak RSS measures the Python process up to the end of import, including
  interpreter and driver memory. MongoDB, Docker and later checks are excluded.
- Latency measures a client query for the 20 most recent temperatures at one
  site, sorted by descending timestamp. It includes fetching the results.
  After ten warm-ups, 100 queries give the median and nearest-rank p95.
  The sites are STATION-CENTRAL-01 for demo and CITY-01 for both city cases.
- Logical bytes describe uncompressed documents. Allocated MiB combines
  MongoDB storageSize and indexSize across all collections, including raw
  records, warnings and run logs. Journal files and Docker image layers are
  outside this figure. One MiB equals 1,048,576 bytes.
- The script counts confirmed batches and reconciles them with completed
  daily runs. Failed runs, rejected readings and inconsistent warnings prevent
  a passing result. It checks every day and compares total document counts.
  Failed runs count daily attempts. The pipeline does not persist a separate
  history of failed individual batch attempts.

One run is a local observation. Repeat with fresh suffixes and report the
spread before making performance claims. The summer sample is about 17% of
one 365-day year at the simulated rate. Importing 62 days of synthetic data
does not establish sustained production throughput or multi-year reliability.
