from src.stream_warning_processor import (
    create_warning_event,
    create_warning_id,
    detect_warning_events,
    determine_warning_level,
)


def create_base_record(metric_type: str = "temperature", value: float = 25.0):
    return {
        "measurement_id": "M-TEST-001",
        "sensor_id": "TEMP-001",
        "station_id": "STATION-TEST-01",
        "timestamp": "2026-08-23T12:00:00",
        "location": "Test Location",
        "metric_type": metric_type,
        "value": value,
        "unit": "C",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "test",
    }


def test_create_warning_id_uses_measurement_id():
    warning_id = create_warning_id("M-TEST-001")

    assert warning_id == "W-M-TEST-001"


def test_ok_value_creates_no_warning_level():
    warning_level = determine_warning_level("temperature", 25.0)

    assert warning_level is None


def test_warning_value_creates_warning_level():
    warning_level = determine_warning_level("temperature", 35.0)

    assert warning_level == "WARNING"


def test_critical_value_creates_critical_level():
    warning_level = determine_warning_level("temperature", 40.0)

    assert warning_level == "CRITICAL"


def test_unknown_metric_type_creates_no_warning_level():
    warning_level = determine_warning_level("unknown_metric", 100.0)

    assert warning_level is None


def test_create_warning_event_returns_none_for_ok_record():
    record = create_base_record(value=25.0)

    warning_event = create_warning_event(record)

    assert warning_event is None


def test_create_warning_event_returns_warning_event():
    record = create_base_record(value=36.0)

    warning_event = create_warning_event(record)

    assert warning_event is not None
    assert warning_event["warning_id"] == "W-M-TEST-001"
    assert warning_event["measurement_id"] == "M-TEST-001"
    assert warning_event["warning_level"] == "WARNING"
    assert warning_event["metric_type"] == "temperature"
    assert warning_event["value"] == 36.0


def test_detect_warning_events_filters_only_warning_records():
    records = [
        create_base_record(value=25.0),
        create_base_record(value=36.0),
        create_base_record(value=41.0),
    ]

    records[1]["measurement_id"] = "M-TEST-002"
    records[2]["measurement_id"] = "M-TEST-003"

    warning_events = detect_warning_events(records)

    assert len(warning_events) == 2
    assert warning_events[0]["warning_level"] == "WARNING"
    assert warning_events[1]["warning_level"] == "CRITICAL"