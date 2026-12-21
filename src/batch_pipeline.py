from datetime import UTC, date, datetime
from uuid import uuid4

from src import config
from src.batch_processor import create_batches, count_batches
from src.batch_run_tracker import BatchRunTracker
from src.data_validator import split_valid_and_failed_records
from src.mongodb_client import MongoDBClient
from src.measurement_window import parse_simulation
from src.sensor_simulator import readings_for_day
from src.stream_warning_processor import process_stored_readings


def create_batch_run_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    unique_suffix = uuid4().hex[:8]
    return f"BR-{timestamp}-{unique_suffix}"


def load_day(day: date, stations: int) -> tuple[int, int, int]:
    """Record each day separately so long imports can be replayed by date."""
    batch_run_id = create_batch_run_id()

    print("Starting municipal sensor batch pipeline.")
    print(f"UTC day: {day}")
    print(f"Batch run ID: {batch_run_id}")

    records = readings_for_day(day, stations)
    print(f"Stations: {stations}")
    print(f"Sensors: {len({row['sensor_id'] for row in records})}")
    print(f"Generated records: {len(records)}")

    valid_records, failed_records = split_valid_and_failed_records(records)
    print(f"Valid records: {len(valid_records)}")
    print(f"Failed records: {len(failed_records)}")

    batches = create_batches(valid_records, config.BATCH_SIZE)
    batch_count = count_batches(valid_records, config.BATCH_SIZE)

    print(f"Batch size: {config.BATCH_SIZE}")
    print(f"Batch count: {batch_count}")

    client = MongoDBClient()
    tracker = BatchRunTracker(client.batch_runs)

    records_processed = 0
    warning_count = 0
    records_failed = len(failed_records)
    last_processed_measurement_id = None

    try:
        client.ping()
        client.create_indexes()

        tracker.start_batch_run(
            batch_run_id=batch_run_id,
            source=f"sensor_simulator:{day}:{stations}stations",
            records_expected=len(records),
            batch_size=config.BATCH_SIZE,
            batch_count=batch_count,
        )

        inserted_raw_records = client.insert_raw_records(records)
        inserted_failed_records = client.insert_failed_records(failed_records)

        print(f"Inserted raw records: {inserted_raw_records}")
        print(f"Inserted failed records: {inserted_failed_records}")

        for batch_number, batch in enumerate(batches, start=1):
            inserted_count = client.upsert_validated_batch(batch)
            ids = [row["measurement_id"] for row in batch]
            checked, detected, _ = process_stored_readings(
                client, {"measurement_id": {"$in": ids}}
            )
            if checked != len(ids):
                raise RuntimeError("Stored readings do not match the batch size.")
            warning_count += detected
            records_processed += len(batch)

            if batch:
                last_processed_measurement_id = batch[-1]["measurement_id"]

            tracker.update_progress(
                batch_run_id=batch_run_id,
                records_processed=records_processed,
                records_failed=records_failed,
                last_processed_measurement_id=last_processed_measurement_id,
            )

            print(
                f"Processed batch {batch_number}/{batch_count}: "
                f"{inserted_count} records written."
            )

        tracker.complete_batch_run(
            batch_run_id=batch_run_id,
            records_processed=records_processed,
            records_failed=records_failed,
            last_processed_measurement_id=last_processed_measurement_id,
        )

        print(f"Detected warning events: {warning_count}")
        print("Daily import completed successfully.")
        print(
            "Validated documents in MongoDB: "
            f"{client.count_documents(config.VALIDATED_COLLECTION)}"
        )
        print(
            "Batch run documents in MongoDB: "
            f"{client.count_documents(config.BATCH_RUN_COLLECTION)}"
        )

        return len(valid_records), records_failed, warning_count

    except Exception as error:
        tracker.fail_batch_run(
            batch_run_id=batch_run_id,
            error_message=str(error),
            records_processed=records_processed,
            records_failed=records_failed,
            last_processed_measurement_id=last_processed_measurement_id,
        )
        print("Batch pipeline failed.")
        print(f"Error: {error}")
        raise

    finally:
        client.close()


def main() -> None:
    plan = parse_simulation("Import one or more complete UTC days in daily batches.")
    config.validate_config()
    valid = rejected = warnings = 0
    for day in plan.dates():
        day_valid, day_rejected, day_warnings = load_day(day, plan.stations)
        valid += day_valid
        rejected += day_rejected
        warnings += day_warnings
    print(f"Days processed: {plan.days}")
    print(f"Valid readings processed: {valid}")
    print(f"Rejected readings: {rejected}")
    print(f"Warnings detected: {warnings}")
    print("Batch pipeline completed successfully.")


if __name__ == "__main__":
    main()
