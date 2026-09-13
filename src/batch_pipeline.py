import argparse
from datetime import UTC, datetime
from uuid import uuid4

from src import config
from src.batch_processor import create_batches, count_batches
from src.batch_run_tracker import BatchRunTracker
from src.data_validator import split_valid_and_failed_records
from src.mongodb_client import MongoDBClient
from src.sensor_simulator import generate_sensor_readings


def create_batch_run_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    unique_suffix = uuid4().hex[:8]
    return f"BR-{timestamp}-{unique_suffix}"

def get_generation_parameters(mode: str) -> dict:
    if mode == "fixed":
        return {
            "start_time": datetime(2026, 8, 23, 0, 0, 0),
            "fixed_seed": True,
        }

    return {
        "start_time": datetime.now(UTC).replace(minute=0, second=0, microsecond=0),
        "fixed_seed": False,
    }

def main() -> None:

    parser = argparse.ArgumentParser(
        description="Run the municipal sensor batch pipeline."
    )
    parser.add_argument(
        "--mode",
        choices=["fixed", "new-batch"],
        default="fixed",
        help="Data generation mode.",
    )
    args = parser.parse_args()

    config.validate_config()

    batch_run_id = create_batch_run_id()

    print("Starting municipal sensor batch pipeline.")
    print(f"Mode: {args.mode}")
    print(f"Batch run ID: {batch_run_id}")

    generation_parameters = get_generation_parameters(args.mode)
    records = generate_sensor_readings(**generation_parameters)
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
    records_failed = len(failed_records)
    last_processed_measurement_id = None

    try:
        client.ping()
        client.create_indexes()

        tracker.start_batch_run(
            batch_run_id=batch_run_id,
            source="sensor_simulator",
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

        print("Batch pipeline completed successfully.")
        print(
            "Validated documents in MongoDB: "
            f"{client.count_documents(config.VALIDATED_COLLECTION)}"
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
        print("Batch pipeline failed.")
        print(f"Error: {error}")
        raise

    finally:
        client.close()


if __name__ == "__main__":
    main()