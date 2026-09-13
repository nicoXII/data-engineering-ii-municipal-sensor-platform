from src.data_validator import split_valid_and_failed_records, validate_record


def create_valid_record():
    return {
        "measurement_id": "M-TEST-001",
        "sensor_id": "TEMP-001",
        "station_id": "STATION-TEST-01",
        "timestamp": "2026-08-23T12:00:00",
        "location": "Test Location",
        "metric_type": "temperature",
        "value": 25.5,
        "unit": "C",
        "status": "OK",
        "quality_flag": "VALID",
        "source": "test",
    }


def test_valid_record_passes_validation():
    record = create_valid_record()

    is_valid, errors = validate_record(record)

    assert is_valid is True
    assert errors == []


def test_missing_required_field_fails_validation():
    record = create_valid_record()
    del record["sensor_id"]

    is_valid, errors = validate_record(record)

    assert is_valid is False
    assert "missing_required_field:sensor_id" in errors


def test_invalid_numeric_value_fails_validation():
    record = create_valid_record()
    record["value"] = "not-a-number"

    is_valid, errors = validate_record(record)

    assert is_valid is False
    assert "invalid_numeric_value:value" in errors


def test_unknown_metric_type_fails_validation():
    record = create_valid_record()
    record["metric_type"] = "unknown_metric"

    is_valid, errors = validate_record(record)

    assert is_valid is False
    assert "unknown_metric_type:unknown_metric" in errors


def test_out_of_range_value_fails_validation():
    record = create_valid_record()
    record["value"] = 999.0

    is_valid, errors = validate_record(record)

    assert is_valid is False
    assert any(error.startswith("value_out_of_range") for error in errors)


def test_split_valid_and_failed_records_separates_records():
    valid_record = create_valid_record()

    invalid_record = create_valid_record()
    invalid_record["measurement_id"] = "M-TEST-002"
    invalid_record["value"] = "invalid"

    valid_records, failed_records = split_valid_and_failed_records(
        [valid_record, invalid_record]
    )

    assert len(valid_records) == 1
    assert len(failed_records) == 1
    assert failed_records[0]["quality_flag"] == "FAILED"
    assert "validation_errors" in failed_records[0]
    assert failed_records[0]["source_row_number"] == 2