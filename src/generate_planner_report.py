from datetime import UTC, datetime
from pathlib import Path
from pprint import pprint
from typing import Any

from src import config
from src.mongodb_client import MongoDBClient


REPORT_OUTPUT_FILE = Path("data/processed/planner_environmental_report.txt")


def create_report_id() -> str:
    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    return f"SUMMARY-{timestamp}"


def get_collection_counts(client: MongoDBClient) -> dict[str, int]:
    return {
        "validated_measurements": client.count_documents(config.VALIDATED_COLLECTION),
        "warning_events": client.count_documents(config.WARNING_COLLECTION),
        "failed_measurements": client.count_documents(config.FAILED_COLLECTION),
        "batch_runs": client.count_documents(config.BATCH_RUN_COLLECTION),
    }


def get_average_values_by_location_and_metric(client: MongoDBClient) -> list[dict[str, Any]]:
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


def get_warning_counts_by_location_and_metric(client: MongoDBClient) -> list[dict[str, Any]]:
    pipeline = [
        {
            "$group": {
                "_id": {
                    "location": "$location",
                    "metric_type": "$metric_type",
                    "warning_level": "$warning_level",
                },
                "warning_count": {"$sum": 1},
            }
        },
        {
            "$project": {
                "_id": 0,
                "location": "$_id.location",
                "metric_type": "$_id.metric_type",
                "warning_level": "$_id.warning_level",
                "warning_count": "$warning_count",
            }
        },
        {"$sort": {"location": 1, "metric_type": 1, "warning_level": 1}},
    ]

    return list(client.warning_events.aggregate(pipeline))


def get_top_warning_locations(client: MongoDBClient, limit: int = 5) -> list[dict[str, Any]]:
    pipeline = [
        {
            "$group": {
                "_id": "$location",
                "warning_count": {"$sum": 1},
            }
        },
        {
            "$project": {
                "_id": 0,
                "location": "$_id",
                "warning_count": "$warning_count",
            }
        },
        {"$sort": {"warning_count": -1}},
        {"$limit": limit},
    ]

    return list(client.warning_events.aggregate(pipeline))


def build_report_text(
    report_id: str,
    collection_counts: dict[str, int],
    averages: list[dict[str, Any]],
    warning_counts: list[dict[str, Any]],
    top_warning_locations: list[dict[str, Any]],
) -> str:
    report_lines = [
        "Municipal Environmental Planner Report",
        "=" * 45,
        f"Report ID: {report_id}",
        f"Created at: {datetime.now(UTC).isoformat()}",
        "",
        "1. Data Availability",
        "-" * 45,
        f"Validated measurements: {collection_counts['validated_measurements']}",
        f"Warning events: {collection_counts['warning_events']}",
        f"Failed measurements: {collection_counts['failed_measurements']}",
        f"Batch runs: {collection_counts['batch_runs']}",
        "",
        "2. Historical Averages by Location and Metric",
        "-" * 45,
    ]

    for average in averages:
        report_lines.append(
            f"{average['location']} | {average['metric_type']} | "
            f"avg={average['average_value']} | "
            f"min={average['minimum_value']} | "
            f"max={average['maximum_value']} | "
            f"records={average['record_count']}"
        )

    report_lines.extend(
        [
            "",
            "3. Warning Counts by Location and Metric",
            "-" * 45,
        ]
    )

    if warning_counts:
        for warning in warning_counts:
            report_lines.append(
                f"{warning['location']} | {warning['metric_type']} | "
                f"{warning['warning_level']} | "
                f"count={warning['warning_count']}"
            )
    else:
        report_lines.append("No warning events found.")

    report_lines.extend(
        [
            "",
            "4. Top Warning Locations",
            "-" * 45,
        ]
    )

    if top_warning_locations:
        for warning_location in top_warning_locations:
            report_lines.append(
                f"{warning_location['location']} | "
                f"warnings={warning_location['warning_count']}"
            )
    else:
        report_lines.append("No warning locations found.")

    report_lines.extend(
        [
            "",
            "5. Interpretation",
            "-" * 45,
            (
                "This report summarizes validated municipal environmental sensor data "
                "for planning purposes. The values can help identify locations and "
                "metrics with repeated warning events. The report is generated from "
                "MongoDB data that was previously validated, stored in batches and "
                "made queryable for downstream use cases."
            ),
            "",
        ]
    )

    return "\n".join(report_lines)


def write_report(report_text: str, output_file: Path = REPORT_OUTPUT_FILE) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    output_file.write_text(report_text, encoding="utf-8")


def create_summary_document(
    report_id: str,
    collection_counts: dict[str, int],
    top_warning_locations: list[dict[str, Any]],
) -> dict[str, Any]:
    return {
        "summary_id": report_id,
        "summary_period": "prototype_full_dataset",
        "created_at": datetime.now(UTC).isoformat(),
        "validated_measurements": collection_counts["validated_measurements"],
        "warning_events": collection_counts["warning_events"],
        "failed_measurements": collection_counts["failed_measurements"],
        "top_warning_locations": top_warning_locations,
        "source": "generate_planner_report",
    }


def main() -> None:
    print("Starting planner report generation.")

    report_id = create_report_id()
    client = MongoDBClient()

    try:
        client.ping()
        client.create_indexes()

        collection_counts = get_collection_counts(client)
        averages = get_average_values_by_location_and_metric(client)
        warning_counts = get_warning_counts_by_location_and_metric(client)
        top_warning_locations = get_top_warning_locations(client)

        report_text = build_report_text(
            report_id=report_id,
            collection_counts=collection_counts,
            averages=averages,
            warning_counts=warning_counts,
            top_warning_locations=top_warning_locations,
        )

        write_report(report_text)

        summary_document = create_summary_document(
            report_id=report_id,
            collection_counts=collection_counts,
            top_warning_locations=top_warning_locations,
        )

        inserted_summary_count = client.insert_environmental_summaries(
            [summary_document]
        )

        print("Planner report generated successfully.")
        print(f"Report file: {REPORT_OUTPUT_FILE}")
        print(f"Inserted environmental summaries: {inserted_summary_count}")
        print("Top warning locations:")
        pprint(top_warning_locations)

    finally:
        client.close()


if __name__ == "__main__":
    main()