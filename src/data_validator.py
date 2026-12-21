import math
from datetime import datetime
from typing import Any

from src.metric_rules import EXPECTED_UNITS, calculate_status


REQUIRED_FIELDS = [
    "measurement_id",
    "sensor_id",
    "station_id",
    "timestamp",
    "location",
    "metric_type",
    "value",
    "unit",
    "status",
    "quality_flag",
    "source",
]


ALLOWED_STATUS_VALUES = {"OK", "WARNING", "CRITICAL"}
ALLOWED_QUALITY_FLAGS = {"VALID"}


# Prototype plausibility ranges.
# These are not legal threshold values. They are used to detect clearly implausible
# simulated sensor records in the local prototype.
PLAUSIBILITY_RANGES = {
    "temperature": (-30.0, 60.0),
    "humidity": (0.0, 100.0),
    "smoke": (0.0, 100.0),
    "co2": (250.0, 5000.0),
    "fine_dust_pm25": (0.0, 500.0),
    "noise": (0.0, 140.0),
}


def validate_required_fields(record: dict[str, Any]) -> list[str]:
    errors = []

    for field in REQUIRED_FIELDS:
        if field not in record:
            errors.append(f"missing_required_field:{field}")
        elif record[field] in ("", None):
            errors.append(f"empty_required_field:{field}")

    return errors


def validate_timestamp(record: dict[str, Any]) -> list[str]:
    timestamp = record.get("timestamp")

    if not timestamp:
        return ["missing_timestamp"]

    try:
        datetime.fromisoformat(str(timestamp))
    except ValueError:
        return ["invalid_timestamp_format"]

    return []


def validate_numeric_value(record: dict[str, Any]) -> list[str]:
    value = record.get("value")

    try:
        if isinstance(value, bool) or not math.isfinite(float(value)):
            return ["invalid_numeric_value:value"]
    except (TypeError, ValueError, OverflowError):
        return ["invalid_numeric_value:value"]

    return []


def validate_status(record: dict[str, Any]) -> list[str]:
    status = record.get("status")

    if status not in ALLOWED_STATUS_VALUES:
        return [f"invalid_status:{status}"]

    return []


def validate_quality_flag(record: dict[str, Any]) -> list[str]:
    quality_flag = record.get("quality_flag")

    if quality_flag not in ALLOWED_QUALITY_FLAGS:
        return [f"invalid_quality_flag:{quality_flag}"]

    return []


def validate_metric_type(record: dict[str, Any]) -> list[str]:
    metric_type = record.get("metric_type")

    if metric_type not in PLAUSIBILITY_RANGES:
        return [f"unknown_metric_type:{metric_type}"]
    if record.get("unit") != EXPECTED_UNITS[metric_type]:
        return [f"invalid_unit:{metric_type}:{record.get('unit')}"]

    return []


def validate_plausibility(record: dict[str, Any]) -> list[str]:
    metric_type = record.get("metric_type")
    value = record.get("value")

    if metric_type not in PLAUSIBILITY_RANGES:
        return []

    try:
        numeric_value = float(value)
    except (TypeError, ValueError, OverflowError):
        return []

    lower_limit, upper_limit = PLAUSIBILITY_RANGES[metric_type]

    if numeric_value < lower_limit or numeric_value > upper_limit:
        return [
            f"value_out_of_range:{metric_type}:{numeric_value}:"
            f"expected_between_{lower_limit}_and_{upper_limit}"
        ]

    return []


def validate_record(record: dict[str, Any]) -> tuple[bool, list[str]]:
    errors = []

    errors.extend(validate_required_fields(record))

    if errors:
        return False, errors

    errors.extend(validate_timestamp(record))
    errors.extend(validate_numeric_value(record))
    errors.extend(validate_status(record))
    errors.extend(validate_quality_flag(record))
    errors.extend(validate_metric_type(record))
    errors.extend(validate_plausibility(record))

    if not errors and record["source"] == "sensor_simulator":
        if record["status"] != calculate_status(record["metric_type"], float(record["value"])):
            errors.append("status_does_not_match_value")

    return len(errors) == 0, errors


def split_valid_and_failed_records(
    records: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    valid_records = []
    failed_records = []

    for index, record in enumerate(records, start=1):
        is_valid, errors = validate_record(record)

        if is_valid:
            valid_records.append({**record, "value": float(record["value"])})
        else:
            failed_record = record.copy()
            failed_record["quality_flag"] = "FAILED"
            failed_record["validation_errors"] = errors
            failed_record["source_row_number"] = index
            failed_records.append(failed_record)

    return valid_records, failed_records
