from datetime import UTC, date, datetime
from uuid import uuid4

from src import config
from src.batch_processor import create_batches
from src.batch_recovery import DailyCheckpoint, RecoveryError
from src.data_validator import split_valid_and_failed_records
from src.mongodb_client import MongoDBClient
from src.measurement_window import parse_simulation
from src.sensor_simulator import readings_for_day
from src.storage_guard import check_storage
from src.stream_warning_processor import process_stored_readings
from src.verify_warning_consistency import compare


def create_batch_run_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    unique_suffix = uuid4().hex[:8]
    return f"BR-{timestamp}-{unique_suffix}"


def check_confirmed(client, batches, state):
    """Verify the saved prefix without rewriting it or replaying its warnings."""
    expected = 0
    for batch in batches[:state["last_confirmed_batch"]]:
        query = {"measurement_id": {"$in": [r["measurement_id"] for r in batch]}}
        saved = {r["measurement_id"]: r for r in client.validated_measurements.find(query, {"_id": 0})}
        if any(saved.get(r["measurement_id"]) != r for r in batch):
            raise RecoveryError("Confirmed measurements differ from the input. Investigate before retry.")
        result = compare(batch, client.warning_events.find(query))
        if any(result[key] for key in ("invalid", "missing", "unexpected", "mismatched", "duplicates")):
            raise RecoveryError("Confirmed warnings are inconsistent. Verify and repair before retry.")
        expected += result["expected"]
    if expected != state["warning_count"]:
        raise RecoveryError("Incorrect warning count in checkpoint.")


def load_day(day: date, stations: int, *, window=None) -> tuple[int, int, int]:
    """Resume an incomplete UTC day, or start a new run for a completed day."""
    print("Starting municipal sensor batch pipeline.")
    print(f"UTC day: {day}")
    records = readings_for_day(day, stations)
    print(f"Stations: {stations}")
    print(f"Sensors: {len({row['sensor_id'] for row in records})}")
    print(f"Generated records: {len(records)}")
    valid_records, failed_records = split_valid_and_failed_records(records)
    print(f"Valid records: {len(valid_records)}")
    print(f"Failed records: {len(failed_records)}")
    batches = create_batches(valid_records, config.BATCH_SIZE)
    batch_count = len(batches)
    print(f"Batch size: {config.BATCH_SIZE}")
    print(f"Batch count: {batch_count}")

    client = MongoDBClient()
    checkpoint = None
    try:
        client.ping()
        if not client.database.write_concern.acknowledged:
            raise RecoveryError("Batch recovery requires acknowledged writes.")
        check_storage(client)
        client.create_indexes()
        checkpoint = DailyCheckpoint.acquire(
            client.batch_runs, f"sensor_simulator:{day}:{stations}stations",
            create_batch_run_id(), records, failed_records, batches, window,
        )
        state = checkpoint.state
        print(f"Batch run ID: {state['batch_run_id']} | Attempt: {state['attempt']}")
        confirmed = state["last_confirmed_batch"]
        if state["attempt"] > 1:
            check_confirmed(client, batches, state)
            print(f"Confirmed batches: {confirmed}/{batch_count}")
            if confirmed < batch_count:
                print(f"Resuming at batch {confirmed + 1}/{batch_count}.")

        if not state["inputs_stored"]:
            check_storage(client)
            raw = client.insert_raw_records(records, run_id=state["batch_run_id"])
            failed = client.insert_failed_records(failed_records, run_id=state["batch_run_id"])
            checkpoint.update({"inputs_stored": True})
            print(f"Inserted raw records: {raw}")
            print(f"Inserted failed records: {failed}")

        for batch_number, batch in enumerate(batches[confirmed:], start=confirmed + 1):
            check_storage(client)
            inserted_count = client.upsert_validated_batch(batch)
            ids = [row["measurement_id"] for row in batch]
            checked, detected, _ = process_stored_readings(
                client, {"measurement_id": {"$in": ids}}
            )
            if checked != len(ids):
                raise RuntimeError("Stored readings do not match the batch size.")
            checkpoint.confirm(batch_number, batch, detected)
            print(f"Processed batch {batch_number}/{batch_count}: {inserted_count} records written.")

        checkpoint.finish()
        print(f"Detected warning events: {state['warning_count']}")
        print("Daily import completed successfully.")
        print(f"Validated documents in MongoDB: {client.count_documents(config.VALIDATED_COLLECTION)}")
        print(f"Batch run documents in MongoDB: {client.count_documents(config.BATCH_RUN_COLLECTION)}")
        return len(valid_records), len(failed_records), state["warning_count"]
    except Exception as error:
        if checkpoint is not None and checkpoint.state["status"] == "running":
            try:
                checkpoint.fail(error)
            except Exception:
                print("Could not record failure. Check the last durable checkpoint and lease.")
        print(f"Batch pipeline failed for {day}. Resolve the cause and retry the same UTC day.")
        raise
    finally:
        client.close()


def pending_days(plan, window):
    """On the same multi-day command, skip the prefix that reached the interrupted day."""
    if plan.days == 1:
        yield plan.start
        return
    client = MongoDBClient()
    try:
        pending = client.batch_runs.find_one(
            {"window": window, "resume_key": {"$exists": True}}, sort=[("source", 1)]
        )
    finally:
        client.close()
    dates = plan.dates()
    if pending:
        for day in dates:
            if pending["source"] == f"sensor_simulator:{day}:{plan.stations}stations":
                print(f"Continuing the interrupted import window at {day}.")
                yield day
                break
        else:
            raise RecoveryError("Checkpoint does not belong to this window.")
    yield from dates


def main() -> None:
    plan = parse_simulation("Import one or more complete UTC days in daily batches.")
    config.validate_config()
    window = f"{plan.start}/{plan.days}/{plan.stations}"
    valid = rejected = warnings = days = 0
    for day in pending_days(plan, window):
        day_valid, day_rejected, day_warnings = load_day(day, plan.stations, window=window)
        days += 1
        valid += day_valid
        rejected += day_rejected
        warnings += day_warnings
    print(f"Days processed: {days}")
    print(f"Valid readings processed: {valid}")
    print(f"Rejected readings: {rejected}")
    print(f"Warnings detected: {warnings}")
    print("Batch pipeline completed successfully.")


if __name__ == "__main__":
    main()
