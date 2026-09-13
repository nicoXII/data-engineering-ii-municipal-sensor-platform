from pprint import pprint

from src import config
from src.mongodb_client import MongoDBClient


def print_section(title: str) -> None:
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def query_latest_readings_per_station(client: MongoDBClient) -> list[dict]:
    pipeline = [
        {"$sort": {"timestamp": -1}},
        {
            "$group": {
                "_id": "$station_id",
                "latest_measurement_id": {"$first": "$measurement_id"},
                "station_id": {"$first": "$station_id"},
                "location": {"$first": "$location"},
                "timestamp": {"$first": "$timestamp"},
                "metric_type": {"$first": "$metric_type"},
                "value": {"$first": "$value"},
                "unit": {"$first": "$unit"},
                "status": {"$first": "$status"},
            }
        },
        {"$sort": {"station_id": 1}},
    ]

    return list(client.validated_measurements.aggregate(pipeline))


def query_active_warning_events(client: MongoDBClient, limit: int = 10) -> list[dict]:
    return list(
        client.warning_events.find(
            {},
            {
                "_id": 0,
                "warning_id": 1,
                "station_id": 1,
                "location": 1,
                "metric_type": 1,
                "value": 1,
                "unit": 1,
                "warning_level": 1,
                "measurement_timestamp": 1,
            },
        )
        .sort("measurement_timestamp", -1)
        .limit(limit)
    )


def query_historical_average_by_location_and_metric(
    client: MongoDBClient,
) -> list[dict]:
    pipeline = [
        {
            "$group": {
                "_id": {
                    "location": "$location",
                    "metric_type": "$metric_type",
                },
                "average_value": {"$avg": "$value"},
                "minimum_value": {"$min": "$value"},
                "maximum_value": {"$max": "$value"},
                "record_count": {"$sum": 1},
            }
        },
        {
            "$project": {
                "_id": 0,
                "location": "$_id.location",
                "metric_type": "$_id.metric_type",
                "average_value": {"$round": ["$average_value", 2]},
                "minimum_value": "$minimum_value",
                "maximum_value": "$maximum_value",
                "record_count": "$record_count",
            }
        },
        {"$sort": {"location": 1, "metric_type": 1}},
    ]

    return list(client.validated_measurements.aggregate(pipeline))


def query_failed_measurements(client: MongoDBClient, limit: int = 10) -> list[dict]:
    return list(
        client.failed_measurements.find(
            {},
            {
                "_id": 0,
                "measurement_id": 1,
                "source_row_number": 1,
                "validation_errors": 1,
                "quality_flag": 1,
            },
        ).limit(limit)
    )


def query_batch_run_status(client: MongoDBClient, limit: int = 5) -> list[dict]:
    return list(
        client.batch_runs.find(
            {},
            {
                "_id": 0,
                "batch_run_id": 1,
                "status": 1,
                "records_expected": 1,
                "records_processed": 1,
                "records_failed": 1,
                "batch_size": 1,
                "batch_count": 1,
                "started_at": 1,
                "finished_at": 1,
                "last_processed_measurement_id": 1,
            },
        )
        .sort("started_at", -1)
        .limit(limit)
    )


def print_results(title: str, results: list[dict]) -> None:
    print_section(title)

    if not results:
        print("No records found.")
        return

    for record in results:
        pprint(record)


def main() -> None:
    print("Starting environmental data query script.")

    client = MongoDBClient()

    try:
        client.ping()

        print_section("Collection Counts")
        print(f"Validated measurements: {client.count_documents(config.VALIDATED_COLLECTION)}")
        print(f"Warning events: {client.count_documents(config.WARNING_COLLECTION)}")
        print(f"Failed measurements: {client.count_documents(config.FAILED_COLLECTION)}")
        print(f"Batch runs: {client.count_documents(config.BATCH_RUN_COLLECTION)}")

        print_results(
            "Latest readings per station",
            query_latest_readings_per_station(client),
        )

        print_results(
            "Recent warning events for warning application",
            query_active_warning_events(client),
        )

        print_results(
            "Historical averages by location and metric",
            query_historical_average_by_location_and_metric(client),
        )

        print_results(
            "Failed measurements for data operations",
            query_failed_measurements(client),
        )

        print_results(
            "Recent batch run status for data operations",
            query_batch_run_status(client),
        )

        print()
        print("Environmental data query script completed successfully.")

    finally:
        client.close()


if __name__ == "__main__":
    main()