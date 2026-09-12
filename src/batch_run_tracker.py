from datetime import UTC, datetime
from typing import Any


class BatchRunTracker:
    def __init__(self, batch_run_collection: Any) -> None:
        self.collection = batch_run_collection

    def start_batch_run(
        self,
        batch_run_id: str,
        source: str,
        records_expected: int,
        batch_size: int,
        batch_count: int,
    ) -> None:
        batch_run_document = {
            "batch_run_id": batch_run_id,
            "source": source,
            "status": "running",
            "records_expected": records_expected,
            "records_processed": 0,
            "records_failed": 0,
            "batch_size": batch_size,
            "batch_count": batch_count,
            "started_at": datetime.now(UTC).isoformat(),
            "finished_at": None,
            "last_processed_measurement_id": None,
            "error_message": None,
        }

        self.collection.insert_one(batch_run_document)

    def update_progress(
        self,
        batch_run_id: str,
        records_processed: int,
        records_failed: int,
        last_processed_measurement_id: str | None,
    ) -> None:
        self.collection.update_one(
            {"batch_run_id": batch_run_id},
            {
                "$set": {
                    "records_processed": records_processed,
                    "records_failed": records_failed,
                    "last_processed_measurement_id": last_processed_measurement_id,
                }
            },
        )

    def complete_batch_run(
        self,
        batch_run_id: str,
        records_processed: int,
        records_failed: int,
        last_processed_measurement_id: str | None,
    ) -> None:
        self.collection.update_one(
            {"batch_run_id": batch_run_id},
            {
                "$set": {
                    "status": "completed",
                    "records_processed": records_processed,
                    "records_failed": records_failed,
                    "last_processed_measurement_id": last_processed_measurement_id,
                    "finished_at": datetime.now(UTC).isoformat(),
                    "error_message": None,
                }
            },
        )

    def fail_batch_run(
        self,
        batch_run_id: str,
        error_message: str,
        records_processed: int,
        records_failed: int,
        last_processed_measurement_id: str | None,
    ) -> None:
        self.collection.update_one(
            {"batch_run_id": batch_run_id},
            {
                "$set": {
                    "status": "failed",
                    "records_processed": records_processed,
                    "records_failed": records_failed,
                    "last_processed_measurement_id": last_processed_measurement_id,
                    "finished_at": datetime.now(UTC).isoformat(),
                    "error_message": error_message,
                }
            },
        )

    def get_batch_run(self, batch_run_id: str) -> dict[str, Any] | None:
        return self.collection.find_one({"batch_run_id": batch_run_id})