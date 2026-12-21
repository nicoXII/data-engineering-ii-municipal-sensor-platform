"""Read-only comparison of one UTC day's stored measurements and warnings."""
from datetime import date

from src.data_validator import validate_record
from src.measurement_window import parse_day
from src.metric_rules import calculate_status
from src.mongodb_client import MongoDBClient
from src.stream_warning_processor import create_warning_id, day_filter


def compare(readings, events) -> dict[str, int]:
    by_id = {row["measurement_id"]: row for row in readings}
    expected = {}
    invalid = 0
    for mid, row in by_id.items():
        valid, _ = validate_record(row)
        if not valid:
            invalid += 1
            continue
        level = calculate_status(row["metric_type"], float(row["value"]))
        if level != row["status"]:
            invalid += 1
        if level != "OK":
            expected[mid] = level

    seen = set()
    unexpected = mismatched = duplicates = 0
    for event in events:
        mid = event.get("measurement_id")
        if mid in seen:
            duplicates += 1
        seen.add(mid)
        if mid not in expected:
            unexpected += 1
            continue
        row = by_id[mid]
        if (
            event.get("warning_id") != create_warning_id(mid)
            or event.get("warning_level") != expected[mid]
            or event.get("measurement_timestamp") != row["timestamp"]
            or any(event.get(k) != row[k] for k in (
                "sensor_id", "station_id", "location", "metric_type", "value", "unit"
            ))
        ):
            mismatched += 1

    return {
        "readings": len(by_id),
        "expected": len(expected),
        "missing": len(expected.keys() - seen),
        "unexpected": unexpected,
        "mismatched": mismatched,
        "duplicates": duplicates,
        "invalid": invalid,
    }


def verify_day(client: MongoDBClient, day: date) -> dict[str, int]:
    query = day_filter(day)
    readings = list(client.validated_measurements.find(query, {"_id": 0}))
    # Also find a matching ID if the event's timestamp was accidentally changed.
    events = client.warning_events.find(
        {"$or": [
            {"measurement_timestamp": query["timestamp"]},
            {"measurement_id": {"$in": [row["measurement_id"] for row in readings]}},
        ]},
        {"_id": 0},
    )
    return compare(readings, events)


def main() -> None:
    day = parse_day("Verify warnings for one stored simulator day without writing data.")
    client = MongoDBClient()
    try:
        result = verify_day(client, day)
    finally:
        client.close()
    print(f"UTC day: {day}")
    for key, value in result.items():
        print(f"{key}: {value}")
    if not result["readings"]:
        raise SystemExit("No validated readings found. Run src.batch_pipeline first.")
    if any(result[key] for key in ("missing", "unexpected", "mismatched", "duplicates", "invalid")):
        raise SystemExit("Warning consistency check failed.")
    print("Warning consistency check passed.")


if __name__ == "__main__":
    main()
