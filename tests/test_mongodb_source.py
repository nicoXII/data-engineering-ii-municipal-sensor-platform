"""Opt-in integration tests. A randomly named database isolates the test data."""
import os
import sys
from datetime import date
from uuid import uuid4

import pytest
from pymongo.errors import BulkWriteError

from src import batch_pipeline, config, stream_warning_processor
from src.measurement_window import FIXED_DAY
from src.mongodb_client import MongoDBClient
from src.sensor_simulator import readings_for_day
from src.verify_warning_consistency import verify_day


@pytest.fixture
def db(monkeypatch):
    uri = os.getenv("TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set TEST_MONGODB_URI to a local test instance.")
    name = "test_shared_source_" + uuid4().hex
    monkeypatch.setattr(config, "MONGODB_URI", uri)
    monkeypatch.setattr(config, "MONGODB_DATABASE", name)
    monkeypatch.setattr(config, "BATCH_SIZE", 1000)
    client = MongoDBClient()
    try:
        client.ping()
        yield client
    finally:
        try:
            client.client.drop_database(name)
        finally:
            client.close()


def snapshot(db):
    return [
        list(c.find().sort("_id", 1))
        for c in (db.raw_measurements, db.validated_measurements, db.warning_events)
    ]


@pytest.mark.parametrize("day", [FIXED_DAY, date(2026, 8, 24)])
def test_end_to_end_and_replay(db, monkeypatch, day):
    args = ["--mode", "fixed"] if day == FIXED_DAY else [
        "--mode", "new-batch", "--date", day.isoformat()
    ]
    monkeypatch.setattr(sys, "argv", ["test", *args])
    with pytest.raises(SystemExit, match="No validated"):
        stream_warning_processor.main()
    batch_pipeline.main()
    before = snapshot(db)
    assert len(before[0]) == len(before[1]) == 1152
    assert len(before[2]) > 0
    assert verify_day(db, day) == {
        "readings": 1152, "expected": len(before[2]), "missing": 0,
        "unexpected": 0, "mismatched": 0, "duplicates": 0, "invalid": 0,
    }
    batch_pipeline.main()
    stream_warning_processor.main()
    assert snapshot(db) == before
    assert db.batch_runs.count_documents({"status": "completed"}) == 2

    event = before[2][0]
    db.warning_events.update_one({"_id": event["_id"]}, {"$inc": {"value": 1}})
    assert verify_day(db, day)["mismatched"] == 1
    stream_warning_processor.main()
    assert snapshot(db) == before


def test_replay_reads_database_without_generating_a_day(db, monkeypatch):
    row = readings_for_day(FIXED_DAY)[0]
    row.update(value=41.37, status="CRITICAL")
    db.validated_measurements.insert_one(row)
    monkeypatch.setattr(sys, "argv", ["test"])
    stream_warning_processor.main()
    assert db.warning_events.count_documents({}) == 1
    warning = db.warning_events.find_one()
    assert warning["value"] == 41.37
    assert warning["measurement_id"] == row["measurement_id"]
    assert db.raw_measurements.count_documents({}) == 0
    with pytest.raises(BulkWriteError):
        db.upsert_validated_batch([{**row, "value": 40.1}])
    assert db.validated_measurements.find_one()["value"] == 41.37


def test_rejected_record_never_reaches_warnings(db, monkeypatch):
    bad = {**readings_for_day(FIXED_DAY)[0], "value": 41, "unit": "ppm"}
    monkeypatch.setattr(batch_pipeline, "readings_for_day", lambda day, stations: [bad])
    monkeypatch.setattr(sys, "argv", ["test"])
    batch_pipeline.main()
    assert db.failed_measurements.count_documents({}) == 1
    assert db.validated_measurements.count_documents({}) == 0
    assert db.warning_events.count_documents({}) == 0


def test_replay_only_repairs_the_selected_utc_day(db, monkeypatch):
    days = [FIXED_DAY, date(2026, 8, 24)]
    for day in days:
        row = readings_for_day(day)[0]
        row.update(value=41.37, status="CRITICAL")
        db.validated_measurements.insert_one(row)
    monkeypatch.setattr(sys, "argv", ["test", "--mode", "new-batch", "--date", "2026-08-24"])
    stream_warning_processor.main()
    assert verify_day(db, days[0])["missing"] == 1
    assert verify_day(db, days[1])["missing"] == 0
    assert db.warning_events.count_documents({}) == 1


def test_city_two_day_batch_and_one_day_retry(db, monkeypatch):
    args = ["test", "--mode", "new-batch", "--date", "2026-07-01", "--stations", "28"]
    monkeypatch.setattr(sys, "argv", [*args, "--days", "2"])
    batch_pipeline.main()
    assert db.batch_runs.count_documents({
        "status": "completed", "records_processed": 8064, "batch_count": 9
    }) == 2
    warnings = db.warning_events.count_documents({})
    assert warnings > 0
    monkeypatch.setattr(sys, "argv", args)
    batch_pipeline.main()
    assert db.raw_measurements.count_documents({}) == 16128
    assert db.validated_measurements.count_documents({}) == 16128
    assert db.failed_measurements.count_documents({}) == 0
    assert db.warning_events.count_documents({}) == warnings
    for day in (date(2026, 7, 1), date(2026, 7, 2)):
        result = verify_day(db, day)
        assert result["readings"] == 8064
        assert all(result[k] == 0 for k in (
            "missing", "unexpected", "mismatched", "duplicates", "invalid"
        ))


def test_hourly_report_detects_silent_station_and_recomputes_after_repair(db, tmp_path, monkeypatch):
    import csv
    from datetime import timedelta
    from decimal import Decimal

    from src import hourly_temperature

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["test", "--stations", "5", "--days", "2"])
    first, second = [readings_for_day(FIXED_DAY + timedelta(days=i), 5) for i in range(2)]
    missing = [r for r in first if r["station_id"] == "CITY-02"]
    db.create_indexes()
    db.upsert_validated_batch([r for r in first if r["station_id"] != "CITY-02"] + second)
    before = db.validated_measurements.count_documents({})
    with pytest.raises(SystemExit, match="Completeness check failed"):
        hourly_temperature.main()
    assert db.validated_measurements.count_documents({}) == before
    folder = tmp_path / "data/processed"
    detail, = folder.glob("hourly_temperature_*.csv")
    profile, = folder.glob("hourly_profile_*.csv")

    def read(path):
        with path.open(encoding="utf-8", newline="") as file:
            return list(csv.DictReader(file))

    rows = read(detail)
    assert len(rows) == 240
    assert sum(r["mean_c"] == "" for r in rows) == 24
    assert sum(r["comparable"] == "True" for r in rows) == 120
    matched = read(profile)
    assert len(matched) == 120 and all(r["comparable_days"] == "1" for r in matched)
    assert Decimal(matched[0]["mean_c"]) == Decimal(rows[120]["mean_c"])
    db.upsert_validated_batch(missing)
    hourly_temperature.main()
    assert all(r["comparable_days"] == "2" for r in read(profile))
    assert len(read(detail)) == 240 and all(r["complete"] == "True" for r in read(detail))
    saved = detail.read_bytes(), profile.read_bytes()
    hourly_temperature.main()
    assert saved == (detail.read_bytes(), profile.read_bytes())


def interrupt_before_second_warning_batch(monkeypatch):
    process = batch_pipeline.process_stored_readings
    attempts = 0

    def stop(client, query):
        nonlocal attempts
        attempts += 1
        if attempts == 2:
            raise ConnectionError("controlled failure after validated write")
        return process(client, query)

    with monkeypatch.context() as patch:
        patch.setattr(batch_pipeline, "process_stored_readings", stop)
        with pytest.raises(ConnectionError):
            batch_pipeline.load_day(FIXED_DAY, 4)


def test_resume_redoes_unconfirmed_warnings_but_skips_confirmed_writes(db, monkeypatch, capsys):
    interrupt_before_second_warning_batch(monkeypatch)
    run = db.batch_runs.find_one()
    assert run["status"] == "failed" and run["last_confirmed_batch"] == 1
    assert run["records_processed"] == 1000
    assert db.validated_measurements.count_documents({}) == 1152
    assert verify_day(db, FIXED_DAY)["missing"] > 0
    capsys.readouterr()
    assert batch_pipeline.load_day(FIXED_DAY, 4) == (1152, 0, 389)
    output = capsys.readouterr().out
    assert "Processed batch 1/" not in output and "Processed batch 2/2: 0" in output
    assert db.batch_runs.count_documents({}) == 1
    after = db.batch_runs.find_one({"_id": run["_id"]})
    assert after["attempt"] == 2 and after["resumed_after_batch"] == 1
    assert after["status"] == "completed" and "resume_key" not in after
    assert db.raw_measurements.count_documents({}) == 1152
    assert db.warning_events.count_documents({}) == 389
    assert verify_day(db, FIXED_DAY)["missing"] == 0


@pytest.mark.parametrize("change", ["batch_size", "input", "position", "warning", "stored"])
def test_resume_rejects_unsafe_checkpoint(db, monkeypatch, change):
    from src.batch_recovery import RecoveryError

    interrupt_before_second_warning_batch(monkeypatch)
    if change == "batch_size":
        monkeypatch.setattr(config, "BATCH_SIZE", 500)
    elif change == "input":
        rows = readings_for_day(FIXED_DAY)
        rows.reverse()
        monkeypatch.setattr(batch_pipeline, "readings_for_day", lambda *_: rows)
    elif change == "position":
        db.batch_runs.update_one({}, {"$set": {"last_processed_measurement_id": "wrong"}})
    elif change == "warning":
        db.warning_events.delete_one({})
    else:
        db.validated_measurements.delete_one({"measurement_id": readings_for_day(FIXED_DAY)[0]["measurement_id"]})
    with pytest.raises(RecoveryError):
        batch_pipeline.load_day(FIXED_DAY, 4)
    assert db.batch_runs.count_documents({}) == 1
    assert db.batch_runs.find_one()["last_confirmed_batch"] == 1


def test_active_owner_and_expired_worker_are_fenced(db):
    from datetime import UTC, datetime, timedelta
    from src.batch_recovery import DailyCheckpoint, RecoveryError

    rows = readings_for_day(FIXED_DAY)[:1]

    def claim():
        return DailyCheckpoint.acquire(db.batch_runs, "demo", "r1", rows, [], [rows], None)

    old = claim()
    with pytest.raises(RecoveryError, match="active"):
        claim()
    db.batch_runs.update_one({}, {"$set": {"lease_until": datetime.now(UTC) - timedelta(seconds=1)}})
    replacement = claim()
    with pytest.raises(RecoveryError, match="ownership"):
        old.confirm(1, rows, 0)
    assert replacement.state["attempt"] == 2
    assert db.batch_runs.find_one()["last_confirmed_batch"] == 0


def test_recover_after_input_write_without_duplicate_rejections(db, monkeypatch):
    from src.batch_recovery import DailyCheckpoint

    valid, bad = readings_for_day(FIXED_DAY)[:2]
    bad.pop("measurement_id")
    monkeypatch.setattr(batch_pipeline, "readings_for_day", lambda *_: [valid, bad])
    original = DailyCheckpoint.update

    def stop(self, fields, **options):
        if fields.get("inputs_stored"):
            raise OSError("checkpoint unavailable")
        return original(self, fields, **options)

    with monkeypatch.context() as patch:
        patch.setattr(DailyCheckpoint, "update", stop)
        with pytest.raises(OSError):
            batch_pipeline.load_day(FIXED_DAY, 4)
    assert batch_pipeline.load_day(FIXED_DAY, 4)[:2] == (1, 1)
    assert db.raw_measurements.count_documents({}) == 2
    assert db.failed_measurements.count_documents({}) == 1


def test_last_checkpoint_can_finish_without_rewriting_any_batch(db, monkeypatch):
    from src.batch_recovery import DailyCheckpoint

    def interrupt(*args):
        raise OSError("interrupted before completion marker")

    with monkeypatch.context() as patch:
        patch.setattr(DailyCheckpoint, "finish", interrupt)
        with pytest.raises(OSError):
            batch_pipeline.load_day(FIXED_DAY, 4)
    assert db.batch_runs.find_one()["last_confirmed_batch"] == 2
    monkeypatch.setattr(MongoDBClient, "upsert_validated_batch", interrupt)
    assert batch_pipeline.load_day(FIXED_DAY, 4) == (1152, 0, 389)
    assert db.batch_runs.find_one()["status"] == "completed"


def test_repeating_interrupted_range_skips_prior_day(db, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test", "--days", "2"])
    upsert = MongoDBClient.upsert_validated_batch
    calls = 0

    def stop(self, rows):
        nonlocal calls
        calls += 1
        if calls == 4:
            raise OSError("interrupted on second day")
        return upsert(self, rows)

    with monkeypatch.context() as patch:
        patch.setattr(MongoDBClient, "upsert_validated_batch", stop)
        with pytest.raises(OSError):
            batch_pipeline.main()
    batch_pipeline.main()
    assert db.batch_runs.count_documents({}) == 2
    assert db.batch_runs.count_documents({"status": "completed"}) == 2
    assert db.batch_runs.count_documents({"resumed_after_batch": 1}) == 1
    assert db.validated_measurements.count_documents({}) == 2304


def test_low_storage_prevents_initial_mutations(db, monkeypatch):
    from src.storage_guard import LowStorageError

    monkeypatch.setenv("MONGODB_MIN_FREE_MIB", str(10**12))
    with pytest.raises(LowStorageError):
        batch_pipeline.load_day(FIXED_DAY, 4)
    assert db.database.list_collection_names() == []


@pytest.mark.parametrize("scenario", ["connection", "storage"])
def test_operational_failure_and_recovery(db, scenario):
    from src.simulate_operational_failures import exercise

    lines = []
    exercise(db, scenario, lines.append)
    assert lines[-1] == f"{scenario.capitalize()} recovery: PASS"
    run = db.batch_runs.find_one()
    assert run["previous_status"] == ("running" if scenario == "connection" else "failed")
    assert run["attempt"] == 2 and run["last_confirmed_batch"] == 9
    assert run["status"] == "completed" and run["resumed_after_batch"] == 3
