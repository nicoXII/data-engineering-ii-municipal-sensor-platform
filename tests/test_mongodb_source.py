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
