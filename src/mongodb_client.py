from typing import Any

from pymongo import ASCENDING, InsertOne, MongoClient, UpdateOne
from pymongo.collection import Collection
from pymongo.database import Database

from src import config


def remove_mongodb_id(record: dict[str, Any]) -> dict[str, Any]:
    cleaned_record = record.copy()
    cleaned_record.pop("_id", None)
    return cleaned_record


class MongoDBClient:
    def __init__(self) -> None:
        config.validate_config()

        self.client: MongoClient = MongoClient(config.MONGODB_URI)
        self.database: Database = self.client[config.MONGODB_DATABASE]

        self.raw_measurements: Collection = self.database[config.RAW_COLLECTION]
        self.validated_measurements: Collection = self.database[
            config.VALIDATED_COLLECTION
        ]
        self.failed_measurements: Collection = self.database[config.FAILED_COLLECTION]
        self.warning_events: Collection = self.database[config.WARNING_COLLECTION]
        self.batch_runs: Collection = self.database[config.BATCH_RUN_COLLECTION]
        self.environmental_summaries: Collection = self.database[
            config.SUMMARY_COLLECTION
        ]

    def ping(self) -> bool:
        self.client.admin.command("ping")
        return True

    def create_indexes(self) -> None:
        self.validated_measurements.create_index(
            [("measurement_id", ASCENDING)],
            unique=True,
        )
        self.validated_measurements.create_index([("sensor_id", ASCENDING)])
        self.validated_measurements.create_index([("station_id", ASCENDING)])
        self.validated_measurements.create_index([("timestamp", ASCENDING)])
        self.validated_measurements.create_index([("location", ASCENDING)])
        self.validated_measurements.create_index([("metric_type", ASCENDING)])
        self.validated_measurements.create_index([("status", ASCENDING)])
        self.validated_measurements.create_index([("quality_flag", ASCENDING)])
        self.validated_measurements.create_index(
            [("station_id", ASCENDING), ("metric_type", ASCENDING), ("timestamp", ASCENDING)]
        )
        self.validated_measurements.create_index(
            [("station_id", ASCENDING), ("timestamp", ASCENDING)]
        )
        self.validated_measurements.create_index(
            [("metric_type", ASCENDING), ("timestamp", ASCENDING)]
        )
        self.validated_measurements.create_index(
            [("status", ASCENDING), ("timestamp", ASCENDING)]
        )

        self.warning_events.create_index([("warning_id", ASCENDING)], unique=True)
        self.warning_events.create_index([("measurement_id", ASCENDING)])
        self.warning_events.create_index([("station_id", ASCENDING)])
        self.warning_events.create_index([("metric_type", ASCENDING)])
        self.warning_events.create_index([("warning_level", ASCENDING)])
        self.warning_events.create_index([("created_at", ASCENDING)])
        self.warning_events.create_index([("measurement_timestamp", ASCENDING)])

        self.batch_runs.create_index([("batch_run_id", ASCENDING)], unique=True)
        self.batch_runs.create_index([("status", ASCENDING)])
        self.batch_runs.create_index([("started_at", ASCENDING)])

        self.failed_measurements.create_index([("measurement_id", ASCENDING)])
        self.failed_measurements.create_index([("source_row_number", ASCENDING)])

        self.environmental_summaries.create_index(
            [("summary_id", ASCENDING)],
            unique=True,
        )
        self.environmental_summaries.create_index([("location", ASCENDING)])
        self.environmental_summaries.create_index([("metric_type", ASCENDING)])
        self.environmental_summaries.create_index([("summary_period", ASCENDING)])

    def upsert_validated_batch(self, records: list[dict[str, Any]]) -> int:
        if not records:
            return 0

        operations = [
            UpdateOne(
                # A changed value for an existing ID must fail the unique index,
                # rather than silently rewriting history during a retry.
                {
                    "measurement_id": record["measurement_id"],
                    "value": record["value"],
                    "unit": record["unit"],
                },
                {"$set": remove_mongodb_id(record)},
                upsert=True,
            )
            for record in records
        ]

        result = self.validated_measurements.bulk_write(
            operations,
            ordered=False,
        )

        return result.upserted_count + result.modified_count

    def insert_failed_records(self, failed_records: list[dict[str, Any]], *, run_id=None) -> int:
        if not failed_records:
            return 0

        cleaned_failed_records = [remove_mongodb_id(record) for record in failed_records]

        if run_id is not None:
            # One quarantine entry per input position within a logical run.
            operations = [
                UpdateOne({"_id": f"reject:{run_id}:{row['source_row_number']}"},
                          {"$setOnInsert": row}, upsert=True)
                for row in cleaned_failed_records
            ]
            return self.failed_measurements.bulk_write(operations, ordered=False).upserted_count
        result = self.failed_measurements.insert_many(cleaned_failed_records)
        return len(result.inserted_ids)

    def insert_raw_records(self, records: list[dict[str, Any]], *, run_id=None) -> int:
        if not records:
            return 0

        operations = [
            UpdateOne(
                {"_id": record.get("measurement_id") or f"invalid:{run_id}:{position}"},
                {"$setOnInsert": remove_mongodb_id(record)},
                upsert=True,
            )
            if record.get("measurement_id") or run_id
            else InsertOne(remove_mongodb_id(record))
            for position, record in enumerate(records)
        ]
        result = self.raw_measurements.bulk_write(operations, ordered=False)
        return result.upserted_count + result.inserted_count

    def insert_warning_events(self, warning_events: list[dict[str, Any]]) -> int:
        if not warning_events:
            return 0

        operations = [
            UpdateOne(
                {"warning_id": warning_event["warning_id"]},
                {
                    "$set": {k: v for k, v in warning_event.items() if k != "created_at"},
                    "$setOnInsert": {"created_at": warning_event["created_at"]},
                },
                upsert=True,
            )
            for warning_event in warning_events
        ]

        result = self.warning_events.bulk_write(
            operations,
            ordered=False,
        )

        return result.upserted_count + result.modified_count

    def insert_environmental_summaries(
        self,
        summaries: list[dict[str, Any]],
    ) -> int:
        if not summaries:
            return 0

        operations = [
            UpdateOne(
                {"summary_id": summary["summary_id"]},
                {"$set": summary},
                upsert=True,
            )
            for summary in summaries
        ]

        result = self.environmental_summaries.bulk_write(
            operations,
            ordered=False,
        )

        return result.upserted_count + result.modified_count

    def count_documents(self, collection_name: str) -> int:
        collection = self.database[collection_name]
        return collection.count_documents({})

    def clear_all_collections(self) -> None:
        self.raw_measurements.delete_many({})
        self.validated_measurements.delete_many({})
        self.failed_measurements.delete_many({})
        self.warning_events.delete_many({})
        self.batch_runs.delete_many({})
        self.environmental_summaries.delete_many({})

    def close(self) -> None:
        self.client.close()
