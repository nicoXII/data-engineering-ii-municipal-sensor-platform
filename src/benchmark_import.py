"""Measure the shared-source pipeline on an empty local MongoDB database."""
import argparse
import csv
import io
import math
import platform
import re
import resource
import subprocess
import sys
from contextlib import redirect_stdout
from datetime import UTC, date, datetime
from pathlib import Path
from statistics import median
from time import perf_counter

import pymongo
from pymongo.uri_parser import parse_uri

from src import config
from src.batch_pipeline import load_day
from src.measurement_window import FIXED_DAY, Simulation
from src.mongodb_client import MongoDBClient
from src.verify_warning_consistency import verify_day

# Test the small network, the larger network and two summer months independently.
CASES = {
    "demo": ("municipal_bench12_day", Simulation(FIXED_DAY, 1, 4), 389),
    "city": ("municipal_bench84_day", Simulation(FIXED_DAY, 1, 28), 691),
    "summer": ("municipal_city84_summer", Simulation(date(2026, 7, 1), 62, 28), 49935),
}
OUTPUT = Path("data/processed")
DEFECTS = ("invalid", "missing", "unexpected", "mismatched", "duplicates")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def preflight(client, database):
    client.ping()
    require(client.database.name == database, "Unexpected database selection.")
    require(not client.database.list_collection_names(),
            f"{database} already contains collections. No import. Use a fresh --suffix.")
    stats = client.database.command("dbStats", scale=1)
    if stats.get("fsTotalSize"):
        free = stats["fsTotalSize"] - stats["fsUsedSize"]
        print(f"Free space on MongoDB filesystem: {free / 2**30:.2f} GiB", flush=True)
        require(free >= 2 * 2**30, "Below the benchmark's 2 GiB free-space buffer.")


def import_days(plan):
    """Include generation, validation, writes, warnings and daily run tracking."""
    completed = 0
    started = perf_counter()
    for day in plan.dates():
        buffer = io.StringIO()
        try:
            with redirect_stdout(buffer):
                valid, rejected, warnings = load_day(day, plan.stations)
        except Exception:
            print(f"Import stopped on {day}. Inspect batch_runs before a retry.", flush=True)
            raise
        # Count actual confirmation messages after storage and warning processing.
        writes = re.findall(r"^Processed batch \d+/\d+: (\d+) records written\.$",
                            buffer.getvalue(), re.MULTILINE)
        require(rejected == 0 and valid == plan.stations * 3 * 96
                and len(writes) == math.ceil(valid / config.BATCH_SIZE)
                and sum(map(int, writes)) == valid, f"Unexpected import result for {day}.")
        completed += len(writes)
        print(f"{day} | {valid} readings | {len(writes)} batches | {warnings} warnings",
              flush=True)
    elapsed = perf_counter() - started
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return elapsed, peak / (2**20 if sys.platform == "darwin" else 1024), completed


def latency(collection, station):
    """Read the latest 20 temperatures at one site, fully consuming the cursor."""
    query = {"station_id": station, "metric_type": "temperature"}
    projection = {"_id": 0, "timestamp": 1, "value": 1}
    timings = []
    for i in range(110):
        start = perf_counter()
        rows = list(collection.find(query, projection).sort("timestamp", -1).limit(20))
        ms = (perf_counter() - start) * 1000
        require(len(rows) == 20, "Incomplete temperature query.")
        if i >= 10:
            timings.append(ms)
    return median(timings), sorted(timings)[94]


def verify(client, plan, expected_events, batches):
    total = plan.days * plan.stations * 3 * 96
    counts = {
        "raw": client.raw_measurements.count_documents({}),
        "validated": client.validated_measurements.count_documents({}),
        "rejected": client.failed_measurements.count_documents({}),
        "warnings": client.warning_events.count_documents({}),
        "daily_runs": client.batch_runs.count_documents({}),
        "failed_runs": client.batch_runs.count_documents({"status": "failed"}),
    }
    require(counts["raw"] == counts["validated"] == total and counts["rejected"] == 0
            and counts["warnings"] == expected_events and counts["daily_runs"] == plan.days,
            f"Unexpected document counts: {counts}")
    runs = list(client.batch_runs.find({"status": "completed"}))
    require(len(runs) == plan.days and sum(r["batch_count"] for r in runs) == batches
            and all(r["records_processed"] == r["records_expected"] == total // plan.days
                    and r["records_failed"] == 0 for r in runs), "Incomplete batch history.")
    validated = client.validated_measurements
    require(len(validated.distinct("station_id")) == plan.stations
            and len(validated.distinct("sensor_id")) == plan.stations * 3,
            "Unexpected network size.")
    for day in plan.dates():
        result = verify_day(client, day)
        require(result["readings"] == total // plan.days and not any(result[k] for k in DEFECTS),
                f"Inconsistent day {day}: {result}")
    return counts


def measure(case, suffix, sync_storage):
    base, plan, expected_events = CASES[case]
    database = base + suffix
    config.MONGODB_DATABASE = database
    config.validate_config()
    require(config.MONGODB_URI.startswith("mongodb://")
            and all(host in {"localhost", "127.0.0.1", "::1"}
                    for host, _ in parse_uri(config.MONGODB_URI)["nodelist"]),
            "Use the local Docker MongoDB URI for this benchmark.")
    print(f"\nBenchmark: {database} | {plan.days} day(s) | {plan.stations * 3} sensors", flush=True)
    client = MongoDBClient()
    try:
        preflight(client, database)
        version = client.client.server_info()["version"]
        timestamp = datetime.now(UTC).isoformat()
        seconds, peak, batches = import_days(plan)
        station = "STATION-CENTRAL-01" if case == "demo" else "CITY-01"
        p50, p95 = latency(client.validated_measurements, station)
        print("Checking all days and warnings...", flush=True)
        counts = verify(client, plan, expected_events, batches)
        # Optional server-wide disk flush on a dedicated local test server only.
        # The timed import and query have already finished.
        synced = False
        if sync_storage:
            try:
                client.client.admin.command("fsync", lock=False)
                synced = True
            except pymongo.errors.OperationFailure:
                print("Disk flush unavailable. Reporting current allocation only.")
        stats = client.database.command("dbStats", scale=1)
        storage, indexes = stats["storageSize"], stats["indexSize"]
        return dict(case=case, database=database, started_utc=timestamp,
                    first_day=plan.start, days=plan.days, sensors=plan.stations * 3,
                    batch_size=config.BATCH_SIZE, completed_batches=batches,
                    **counts, consistency="PASS", import_seconds=round(seconds, 4),
                    readings_per_second=round(counts["validated"] / seconds, 2),
                    python_peak_rss_mib=round(peak, 2), query_p50_ms=round(p50, 4),
                    query_p95_ms=round(p95, 4), synced=synced,
                    logical_bytes=int(stats["dataSize"]),
                    storage_bytes=int(storage), index_bytes=int(indexes),
                    allocated_mib=round((storage + indexes) / 2**20, 2),
                    python=platform.python_version(), pymongo=pymongo.version,
                    mongodb=version, os=platform.system(), arch=platform.machine())
    finally:
        client.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--case", choices=CASES, help="Default: all three, in separate processes")
    parser.add_argument("--suffix", default="", help="Optional fresh run label, e.g. run2")
    parser.add_argument("--sync-storage", action="store_true",
                        help="Flush the dedicated local server before reading disk usage")
    args = parser.parse_args()
    require(re.fullmatch(r"[a-zA-Z0-9_]{0,20}", args.suffix), "Invalid run label.")
    if not args.case:
        for name in CASES:
            cmd = [sys.executable, "-m", "src.benchmark_import",
                   "--case", name, "--suffix", args.suffix]
            if args.sync_storage:
                cmd.append("--sync-storage")
            result = subprocess.run(cmd)
            if result.returncode:
                raise SystemExit(result.returncode)
        return
    suffix = "_" + args.suffix if args.suffix else ""
    OUTPUT.mkdir(parents=True, exist_ok=True)
    output = OUTPUT / f"benchmark{suffix}.csv"
    row = measure(args.case, suffix, args.sync_storage)
    with output.open("a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(row))
        if file.tell() == 0:
            writer.writeheader()
        writer.writerow(row)
    for key, value in row.items():
        print(f"{key}: {value}")
    print(f"Verified result saved to {output}")


if __name__ == "__main__":
    main()
