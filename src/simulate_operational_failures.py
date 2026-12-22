"""Rehearse a lost MongoDB connection and a capacity stop on isolated local data."""
import os
import select
import socket
import socketserver
import threading
import time
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from uuid import uuid4

from pymongo.errors import ConnectionFailure
from pymongo.uri_parser import parse_uri

from src import batch_pipeline, batch_recovery, config
from src.batch_recovery import DailyCheckpoint
from src.measurement_window import FIXED_DAY
from src.mongodb_client import MongoDBClient
from src.storage_guard import MIB, LowStorageError, check_storage
from src.verify_warning_consistency import verify_day

REPORT = Path("data/processed/operational_failures.txt")


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def local_address(uri):
    if not uri.startswith("mongodb://"):
        raise ValueError("Use the local standalone MongoDB container.")
    parsed = parse_uri(uri)
    nodes = parsed["nodelist"]
    if (len(nodes) != 1 or nodes[0][0] not in ("localhost", "127.0.0.1", "::1")
            or parsed["options"].get("replicaSet") or parsed["options"].get("loadBalanced")):
        raise ValueError("Use one loopback address and a standalone MongoDB server.")
    return nodes[0]


@contextmanager
def temporary_link(uri):
    """Forward this worker's loopback sockets until cut(), leaving MongoDB online."""
    address = local_address(uri)
    offline = threading.Event()

    class Relay(socketserver.BaseRequestHandler):
        def handle(self):
            if offline.is_set():
                return
            try:
                with socket.create_connection(address, timeout=4) as upstream:
                    downstream = self.request
                    downstream.settimeout(4)
                    while not offline.is_set():
                        ready, _, _ = select.select([downstream, upstream], [], [], 0.05)
                        for source in ready:
                            chunk = source.recv(65536)
                            if not chunk:
                                return
                            target = upstream if source is downstream else downstream
                            target.sendall(chunk)
            except OSError:
                return

    parts = urlsplit(uri)
    auth, separator, _ = parts.netloc.rpartition("@")
    options = [(k, v) for k, v in parse_qsl(parts.query)
               if k.lower() not in ("serverselectiontimeoutms", "directconnection", "sockettimeoutms")]
    options.extend([("directConnection", "true"), ("serverSelectionTimeoutMS", "1500"),
                    ("socketTimeoutMS", "5000")])
    with socketserver.ThreadingTCPServer(("127.0.0.1", 0), Relay) as server:
        worker = threading.Thread(target=server.serve_forever, args=(0.05,), daemon=True)
        worker.start()

        def cut():
            offline.set()
            server.shutdown()
            server.server_close()  # Wait for the active relay connections to close.

        try:
            netloc = f"{auth}{separator}127.0.0.1:{server.server_address[1]}"
            yield urlunsplit(parts._replace(netloc=netloc, query=urlencode(options))), cut
        finally:
            offline.set()
            server.shutdown()
            worker.join()


def interrupt(case, client, log):
    original = DailyCheckpoint.confirm
    if case == "connection":
        with temporary_link(config.MONGODB_URI) as (uri, cut):
            def disconnect(self, number, batch, warnings):
                if number == 4:
                    cut()
                original(self, number, batch, warnings)

            with (patch.object(config, "MONGODB_URI", uri),
                  patch.object(batch_recovery, "LEASE_SECONDS", 3),
                  patch.object(DailyCheckpoint, "confirm", disconnect)):
                try:
                    batch_pipeline.load_day(FIXED_DAY, 28)
                except ConnectionFailure as exc:
                    log(f"Connection interrupted before checkpoint 4: {type(exc).__name__}")
                    return
    else:
        total = client.client.local.command("dbStats", scale=1)["fsTotalSize"]
        simulated_floor = int(total // MIB) + 1

        def raise_floor(self, number, batch, warnings):
            original(self, number, batch, warnings)
            if number == 3:
                # A temporary threshold tests the real guard without filling the volume.
                os.environ["MONGODB_MIN_FREE_MIB"] = str(simulated_floor)

        with patch.dict(os.environ), patch.object(DailyCheckpoint, "confirm", raise_floor):
            try:
                batch_pipeline.load_day(FIXED_DAY, 28)
            except LowStorageError as exc:
                log(f"Simulated storage threshold after checkpoint 3: {exc}")
                return
    raise RuntimeError(f"Expected {case} interruption did not occur.")


def exercise(client, case, log):
    require(case in ("connection", "storage"), "Unknown scenario.")
    log(f"Scenario: {case} | Database: {client.database.name}")
    require(not client.database.list_collection_names(), "Expected an empty demo database.")
    log(f"Actual free space before test: {check_storage(client) // MIB} MiB")
    interrupt(case, client, log)
    before = client.batch_runs.find_one()
    stored = client.validated_measurements.count_documents({})
    expected = (4000, "running") if case == "connection" else (3000, "failed")
    require(before and (stored, before["status"]) == expected
            and before["last_confirmed_batch"] == 3 and before["records_processed"] == 3000
            and before["attempt"] == 1, "Unexpected state after interruption.")
    log(f"Run ID: {before['batch_run_id']} | Status: {before['status']}")
    log(f"Confirmed: 3000 | Stored: {stored} | Last checkpoint: 3")
    if case == "connection":
        expires = before["lease_until"].replace(tzinfo=UTC)
        time.sleep(max(0, (expires - datetime.now(UTC)).total_seconds()) + 0.1)
    else:
        require(before.get("last_error") == "LowStorageError", "Wrong reason for stop.")

    batch_pipeline.load_day(FIXED_DAY, 28)
    after = client.batch_runs.find_one({"_id": before["_id"]})
    require(client.batch_runs.count_documents({}) == 1 and after and after["status"] == "completed"
            and after["attempt"] == 2 and after["resumed_after_batch"] == 3
            and after["last_confirmed_batch"] == 9 and after["records_processed"] == 8064
            and after["warning_count"] == 691 and "resume_key" not in after, "Invalid final checkpoint.")
    counts = [c.count_documents({}) for c in (client.raw_measurements, client.validated_measurements,
                                             client.warning_events, client.failed_measurements)]
    require(counts == [8064, 8064, 691, 0], f"Unexpected counts: {counts}")
    require(verify_day(client, FIXED_DAY) == dict(readings=8064, expected=691, missing=0,
            unexpected=0, mismatched=0, duplicates=0, invalid=0), "Warning consistency failed.")
    log("Resume: batch 4/9 | Attempts: 2 | Validated: 8064 | Warnings: 691 | Rejected: 0")
    log(f"{case.capitalize()} recovery: PASS")


def main():
    local_address(config.MONGODB_URI or "")
    lines = []

    def log(text):
        print(text, flush=True)
        lines.append(text)

    log(f"Operational drills | {datetime.now(UTC).isoformat()} | Source: {FIXED_DAY} UTC")
    for case in ("connection", "storage"):
        name = f"municipal_{case}_{uuid4().hex[:12]}"
        with patch.object(config, "MONGODB_DATABASE", name), patch.object(config, "BATCH_SIZE", 1000):
            client = MongoDBClient()
            try:
                exercise(client, case, log)
            finally:
                client.close()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Evidence: {REPORT}")


if __name__ == "__main__":
    main()
