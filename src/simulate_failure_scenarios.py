from datetime import UTC, datetime
from pprint import pprint
from typing import Any

from src import config
from src.batch_processor import create_batches, count_batches
from src.batch_run_tracker import BatchRunTracker
from src.data_validator import split_valid_and_failed_records
from src.mongodb_client import MongoDBClient


def create_failure_run_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"FAILURE-SCENARIO-{timestamp}"


def create_valid_record() -> dict[str, Any]:
    return {
        "measurement_id": "FAILURE-TEST-VALID-001",
        "sensor_id": "TEMP-FAILURE-001",
        "station_id": "STATION-FAILURE-01",
        "timestamp": "2026-08-24T12:00:00",
        "location": "Failure Test District",
        "metric_type": "temperature",
        "value": 28.5,
        "unit": "C",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "failure_scenario",
    }


def create_invalid_records() -> list[dict[str, Any]]:
    missing_required_field = {
        "measurement_id": "FAILURE-TEST-INVALID-001",
        "station_id": "STATION-FAILURE-01",
        "timestamp": "2026-08-24T12:15:00",
        "location": "Failure Test District",
        "metric_type": "temperature",
        "value": 29.1,
        "unit": "C",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "failure_scenario",
    }

    invalid_numeric_value = {
        "measurement_id": "FAILURE-TEST-INVALID-002",
        "sensor_id": "TEMP-FAILURE-002",
        "station_id": "STATION-FAILURE-01",
        "timestamp": "2026-08-24T12:30:00",
        "location": "Failure Test District",
        "metric_type": "temperature",
        "value": "not-a-number",
        "unit": "C",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "failure_scenario",
    }

    unknown_metric_type = {
        "measurement_id": "FAILURE-TEST-INVALID-003",
        "sensor_id": "UNKNOWN-FAILURE-001",
        "station_id": "STATION-FAILURE-01",
        "timestamp": "2026-08-24T12:45:00",
        "location": "Failure Test District",
        "metric_type": "unknown_metric",
        "value": 100.0,
        "unit": "unknown",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "failure_scenario",
    }

    out_of_range_value = {
        "measurement_id": "FAILURE-TEST-INVALID-004",
        "sensor_id": "TEMP-FAILURE-003",
        "station_id": "STATION-FAILURE-01",
        "timestamp": "2026-08-24T13:00:00",
        "location": "Failure Test District",
        "metric_type": "temperature",
        "value": 999.0,
        "unit": "C",
        "status": "CRITICAL",
        "quality_flag": "VALID",
        "source": "failure_scenario",
    }

    invalid_timestamp = {
        "measurement_id": "FAILURE-TEST-INVALID-005",
        "sensor_id": "TEMP-FAILURE-004",
        "station_id": "STATION-FAILURE-01",
        "timestamp": "invalid-timestamp",
        "location": "Failure Test District",
        "metric_type": "temperature",
        "value": 24.0,
        "unit": "C",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "failure_scenario",
    }

    return [
        missing_required_field,
        invalid_numeric_value,
        unknown_metric_type,
        out_of_range_value,
        invalid_timestamp,
    ]


def create_failure_scenario_records() -> list[dict[str, Any]]:
    return [create_valid_record(), *create_invalid_records()]


def main() -> None:
    print("Starting failure scenario simulation.")

    batch_run_id = create_failure_run_id()
    records = create_failure_scenario_records()

    valid_records, failed_records = split_valid_and_failed_records(records)
    batches = create_batches(valid_records, config.BATCH_SIZE)
    batch_count = count_batches(valid_records, config.BATCH_SIZE)

    print(f"Failure scenario run ID: {batch_run_id}")
    print(f"Input records: {len(records)}")
    print(f"Valid records: {len(valid_records)}")
    print(f"Failed records: {len(failed_records)}")

    client = MongoDBClient()
    tracker = BatchRunTracker(client.batch_runs)

    records_processed = 0
    records_failed = len(failed_records)
    last_processed_measurement_id = None

    try:
        client.ping()
        client.create_indexes()

        tracker.start_batch_run(
            batch_run_id=batch_run_id,
            source="failure_scenario",
            records_expected=len(records),
            batch_size=config.BATCH_SIZE,
            batch_count=batch_count,
        )

        inserted_failed_records = client.insert_failed_records(failed_records)
        print(f"Inserted failed records: {inserted_failed_records}")

        for batch_number, batch in enumerate(batches, start=1):
            inserted_count = client.upsert_validated_batch(batch)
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
                f"Processed valid batch {batch_number}/{batch_count}: "
                f"{inserted_count} valid records written."
            )

        tracker.complete_batch_run(
            batch_run_id=batch_run_id,
            records_processed=records_processed,
            records_failed=records_failed,
            last_processed_measurement_id=last_processed_measurement_id,
        )

        print()
        print("Failure scenario completed successfully.")
        print("Failed record examples:")
        for failed_record in failed_records:
            pprint(
                {
                    "measurement_id": failed_record.get("measurement_id"),
                    "quality_flag": failed_record.get("quality_flag"),
                    "validation_errors": failed_record.get("validation_errors"),
                    "source_row_number": failed_record.get("source_row_number"),
                }
            )

        print()
        print(
            "Validated documents in MongoDB: "
            f"{client.count_documents(config.VALIDATED_COLLECTION)}"
        )
        print(
            "Failed documents in MongoDB: "
            f"{client.count_documents(config.FAILED_COLLECTION)}"
        )
        print(
            "Batch run documents in MongoDB: "
            f"{client.count_documents(config.BATCH_RUN_COLLECTION)}"
        )

    except Exception as error:
        tracker.fail_batch_run(
            batch_run_id=batch_run_id,
            error_message=str(error),
            records_processed=records_processed,
            records_failed=records_failed,
            last_processed_measurement_id=last_processed_measurement_id,
        )
        print("Failure scenario simulation failed unexpectedly.")
        print(f"Error: {error}")
        raise

    finally:
        client.close()


if __name__ == "__main__":
    main()