"""Stop a disposable child process after write 4, then run the ordinary loader."""
import os
import subprocess
import sys
import time
from datetime import UTC, datetime
from multiprocessing import get_context
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from pymongo.uri_parser import parse_uri

from src import batch_pipeline, batch_recovery, config
from src.measurement_window import FIXED_DAY
from src.mongodb_client import MongoDBClient
from src.verify_warning_consistency import verify_day

CRASH_CODE = 73
REPORT = Path("data/processed/batch_recovery.txt")


def require(ok, message):
    if not ok:
        raise SystemExit(message)


def interrupted_worker(database):
    """Only this child uses a short lease and a fault-injection hook."""
    config.MONGODB_DATABASE = database
    config.BATCH_SIZE = 1000
    batch_recovery.LEASE_SECONDS = 3
    process = batch_pipeline.process_stored_readings
    calls = 0

    def stop_on_four(client, query):
        nonlocal calls
        calls += 1
        if calls == 4:
            print("Controlled stop: batch 4 stored, warning processing pending.", flush=True)
            os._exit(CRASH_CODE)  # Simulate a process crash without executing cleanup.
        return process(client, query)

    with patch.object(batch_pipeline, "process_stored_readings", stop_on_four):
        batch_pipeline.load_day(FIXED_DAY, 28)


def run():
    uri = config.MONGODB_URI or ""
    require(uri.startswith("mongodb://") and all(
        host in ("127.0.0.1", "::1", "localhost") for host, _ in parse_uri(uri)["nodelist"]
    ), "Run the demo on the local MongoDB container.")
    database = "municipal_recovery_" + uuid4().hex[:12]
    config.MONGODB_DATABASE = database
    client = MongoDBClient()
    lines = []

    def log(message):
        print(message, flush=True)
        lines.append(message)

    try:
        log(f"Recovery demo database: {database}")
        require(not client.database.list_collection_names(), "Demo database is not empty.")
        child = get_context("spawn").Process(target=interrupted_worker, args=(database,))
        child.start()
        child.join()
        require(child.exitcode == CRASH_CODE, f"Unexpected worker exit: {child.exitcode}")
        before = client.batch_runs.find_one({"status": "running"})
        require(before and before["last_confirmed_batch"] == 3 and before["records_processed"] == 3000,
                "Unexpected checkpoint after interruption.")
        stored = client.validated_measurements.count_documents({})
        require(stored == 4000, "Batch 4 did not reach validated storage.")
        log(f"Run ID: {before['batch_run_id']}")
        log("Stopped before warning processing for batch 4.")
        log(f"Confirmed: 3 batches / 3000 readings. Stored: {stored} readings.")
        # The crash left a running owner. Wait for the demonstration lease to expire.
        expires = before["lease_until"].replace(tzinfo=UTC)
        time.sleep(max(0, (expires - datetime.now(UTC)).total_seconds()) + 0.1)
        log("Restarting the standard pipeline without a batch offset.")
        result = subprocess.run(
            [sys.executable, "-m", "src.batch_pipeline", "--mode", "fixed", "--stations", "28"],
            env=dict(os.environ, MONGODB_DATABASE=database, BATCH_SIZE="1000"),
            stdout=subprocess.PIPE, text=True,
        )
        print(result.stdout, end="")
        result.check_returncode()
        batches = [int(s.split()[2].split("/")[0]) for s in result.stdout.splitlines()
                   if s.startswith("Processed batch ")]
        require(batches == list(range(4, 10)), f"Unexpected batch sequence: {batches}")
        after = client.batch_runs.find_one({"batch_run_id": before["batch_run_id"]})
        require(client.batch_runs.count_documents({}) == 1 and after["status"] == "completed"
                and after["attempt"] == 2 and after["resumed_after_batch"] == 3
                and after["last_confirmed_batch"] == 9 and after["records_processed"] == 8064
                and after["warning_count"] == 691 and "resume_key" not in after,
                "Run history inconsistent.")
        check = verify_day(client, FIXED_DAY)
        require(check == dict(readings=8064, expected=691, missing=0, unexpected=0,
                              mismatched=0, duplicates=0, invalid=0),
                f"Warning verification failed: {check}")
        counts = [c.count_documents({}) for c in (
            client.raw_measurements, client.validated_measurements,
            client.warning_events, client.failed_measurements)]
        require(counts == [8064, 8064, 691, 0], f"Unexpected collection counts: {counts}")
        log(f"Processed after restart: {batches}")
        log("One completed run, two attempts, nine confirmed batches.")
        log("Raw: 8064 | Validated: 8064 | Warnings: 691 | Rejected: 0")
        log("Warning consistency: PASS")
        log("Batch recovery: PASS")
        REPORT.parent.mkdir(parents=True, exist_ok=True)
        REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"Evidence: {REPORT}")
    finally:
        client.close()


if __name__ == "__main__":
    run()
