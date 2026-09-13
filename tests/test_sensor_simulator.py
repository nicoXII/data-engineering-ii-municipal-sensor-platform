from src.sensor_simulator import FIELDNAMES, generate_sensor_readings


def test_generate_sensor_readings_creates_expected_number_of_records():
    records = generate_sensor_readings(hours=24, interval_minutes=15)

    assert len(records) == 1152


def test_generate_sensor_readings_contains_required_fields():
    records = generate_sensor_readings(hours=1, interval_minutes=15)

    assert records

    first_record = records[0]

    for field in FIELDNAMES:
        assert field in first_record


def test_generate_sensor_readings_is_deterministic():
    first_run = generate_sensor_readings(hours=1, interval_minutes=15)
    second_run = generate_sensor_readings(hours=1, interval_minutes=15)

    assert first_run == second_run


def test_generated_records_have_valid_status_values():
    records = generate_sensor_readings(hours=1, interval_minutes=15)
    allowed_status_values = {"OK", "WARNING", "CRITICAL"}

    for record in records:
        assert record["status"] in allowed_status_values