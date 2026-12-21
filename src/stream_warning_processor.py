"""Derive warning events exclusively from persisted, validated readings."""
from datetime import UTC, date, datetime, timedelta
from itertools import islice
from typing import Any

from src import config
from src.data_validator import validate_record
from src.measurement_window import parse_day
from src.mongodb_client import MongoDBClient
from src.metric_rules import WARNING_THRESHOLDS, calculate_status


def create_warning_id(measurement_id: str) -> str:
    return f"W-{measurement_id}"


def determine_warning_level(metric_type: str, value: float) -> str | None:
    if metric_type not in WARNING_THRESHOLDS:
        return None
    status = calculate_status(metric_type, value)
    return None if status == "OK" else status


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


def day_filter(day: date) -> dict:
    # Simulator timestamps are UTC ISO strings. The end boundary is exclusive.
    return {
        "source": "sensor_simulator",
        "timestamp": {"$gte": day.isoformat(), "$lt": (day + timedelta(days=1)).isoformat()},
    }


def process_stored_readings(client: MongoDBClient, query: dict) -> tuple[int, int, int]:
    """Return records checked, events detected and events inserted or changed."""
    checked = detected = written = 0
    with client.validated_measurements.find(query, {"_id": 0}) as cursor:
        while rows := list(islice(cursor, config.BATCH_SIZE)):
            for row in rows:
                valid, errors = validate_record(row)
                if not valid:
                    raise ValueError(f"Invalid record in validated_measurements: {errors}")
            events = detect_warning_events(rows)
            written += client.insert_warning_events(events)
            detected += len(events)
            checked += len(rows)
    return checked, detected, written


def main() -> None:
    day = parse_day("Replay warnings for a UTC day already loaded into MongoDB.")
    client = MongoDBClient()
    try:
        client.ping()
        client.create_indexes()
        checked, detected, written = process_stored_readings(client, day_filter(day))
        if not checked:
            raise SystemExit(
                f"No validated simulator readings for {day}. Run src.batch_pipeline first."
            )
        print(f"UTC day: {day}")
        print(f"Validated readings checked: {checked}")
        print(f"Detected warning events: {detected}")
        print(f"Warning events inserted or changed: {written}")
        print("Warning processor completed successfully.")
    finally:
        client.close()


if __name__ == "__main__":
    main()
