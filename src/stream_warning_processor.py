import argparse
from datetime import UTC, datetime
from typing import Any

from src.mongodb_client import MongoDBClient
from src.sensor_simulator import WARNING_THRESHOLDS, generate_sensor_readings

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

def create_warning_id(measurement_id: str) -> str:
    return f"W-{measurement_id}"


def determine_warning_level(metric_type: str, value: float) -> str | None:
    thresholds = WARNING_THRESHOLDS.get(metric_type)

    if thresholds is None:
        return None

    if value >= thresholds["critical"]:
        return "CRITICAL"

    if value >= thresholds["warning"]:
        return "WARNING"

    return None


def create_warning_event(record: dict[str, Any]) -> dict[str, Any] | None:
    metric_type = record.get("metric_type")
    value = float(record.get("value"))

    warning_level = determine_warning_level(metric_type, value)

    if warning_level is None:
        return None

    measurement_id = record["measurement_id"]

    return {
        "warning_id": create_warning_id(measurement_id),
        "measurement_id": measurement_id,
        "sensor_id": record["sensor_id"],
        "station_id": record["station_id"],
        "location": record["location"],
        "metric_type": metric_type,
        "value": value,
        "unit": record["unit"],
        "warning_level": warning_level,
        "measurement_timestamp": record["timestamp"],
        "created_at": datetime.now(UTC).isoformat(),
        "source": "stream_warning_processor",
    }


def detect_warning_events(records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    warning_events = []

    for record in records:
        warning_event = create_warning_event(record)

        if warning_event is not None:
            warning_events.append(warning_event)

    return warning_events


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the lightweight near-real-time warning processor."
    )
    parser.add_argument(
        "--mode",
        choices=["fixed", "new-batch"],
        default="fixed",
        help="Data generation mode.",
    )
    args = parser.parse_args()

    print("Starting lightweight near-real-time warning processor.")
    print(f"Mode: {args.mode}")

    generation_parameters = get_generation_parameters(args.mode)
    records = generate_sensor_readings(**generation_parameters)

    print(f"Generated recent sensor records: {len(records)}")

    warning_events = detect_warning_events(records)
    print(f"Detected warning events: {len(warning_events)}")

    client = MongoDBClient()

    try:
        client.ping()
        client.create_indexes()

        inserted_warning_events = client.insert_warning_events(warning_events)

        print(f"Warning events written to MongoDB: {inserted_warning_events}")
        print(
            "Warning event documents in MongoDB: "
            f"{client.count_documents('warning_events')}"
        )

        if warning_events:
            print("Example warning event:")
            print(warning_events[0])

        print("Warning processor completed successfully.")

    finally:
        client.close()


if __name__ == "__main__":
    main()