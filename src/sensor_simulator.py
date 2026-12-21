import csv
import random
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path

from src.measurement_window import FIXED_DAY, parse_day
from src.metric_rules import EXPECTED_UNITS, calculate_status


OUTPUT_FILE = Path("data/raw/municipal_sensor_readings.csv")
RANDOM_SEED = 42

STATIONS = [
    {
        "station_id": "STATION-CENTRAL-01",
        "location": "City Centre",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-001", "unit": EXPECTED_UNITS["temperature"]},
            "humidity": {"sensor_id": "HUM-001", "unit": EXPECTED_UNITS["humidity"]},
            "smoke": {"sensor_id": "SMOKE-001", "unit": EXPECTED_UNITS["smoke"]},
        },
    },
    {
        "station_id": "STATION-PARK-01",
        "location": "Central Park",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-002", "unit": EXPECTED_UNITS["temperature"]},
            "humidity": {"sensor_id": "HUM-002", "unit": EXPECTED_UNITS["humidity"]},
            "noise": {"sensor_id": "NOISE-001", "unit": EXPECTED_UNITS["noise"]},
        },
    },
    {
        "station_id": "STATION-INDUSTRIAL-01",
        "location": "Industrial Area",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-003", "unit": EXPECTED_UNITS["temperature"]},
            "co2": {"sensor_id": "CO2-001", "unit": EXPECTED_UNITS["co2"]},
            "fine_dust_pm25": {"sensor_id": "PM25-001", "unit": EXPECTED_UNITS["fine_dust_pm25"]},
        },
    },
    {
        "station_id": "STATION-RESIDENTIAL-01",
        "location": "Residential District",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-004", "unit": EXPECTED_UNITS["temperature"]},
            "humidity": {"sensor_id": "HUM-003", "unit": EXPECTED_UNITS["humidity"]},
            "noise": {"sensor_id": "NOISE-002", "unit": EXPECTED_UNITS["noise"]},
        },
    },
]


METRIC_RANGES = {
    "temperature": (18.0, 42.0),
    "humidity": (35.0, 85.0),
    "smoke": (0.0, 12.0),
    "co2": (350.0, 1800.0),
    "fine_dust_pm25": (5.0, 90.0),
    "noise": (35.0, 95.0),
}


FIELDNAMES = [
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


def create_measurement_id(
    station_id: str,
    sensor_id: str,
    metric_type: str,
    timestamp: datetime,
) -> str:
    timestamp_part = timestamp.strftime("%Y%m%dT%H%M%S")
    return f"{station_id}_{sensor_id}_{metric_type}_{timestamp_part}"


def generate_value(metric_type: str, rng: random.Random) -> float:
    lower, upper = METRIC_RANGES[metric_type]
    return round(rng.uniform(lower, upper), 2)


def generate_sensor_readings(
    hours: int = 24,
    interval_minutes: int = 15,
    start_time: datetime | None = None,
    fixed_seed: bool = True,
    seed: int = RANDOM_SEED,
) -> list[dict]:
    rng = random.Random(seed if fixed_seed else None)
    if start_time is None:
        start_time = datetime.combine(FIXED_DAY, time.min, tzinfo=UTC)
    elif start_time.tzinfo is None:
        start_time = start_time.replace(tzinfo=UTC)
    else:
        start_time = start_time.astimezone(UTC)

    readings = []

    number_of_steps = int((hours * 60) / interval_minutes)

    for step in range(number_of_steps):
        timestamp = start_time + timedelta(minutes=step * interval_minutes)

        for station in STATIONS:
            station_id = station["station_id"]
            location = station["location"]

            for metric_type, sensor_config in station["sensors"].items():
                sensor_id = sensor_config["sensor_id"]
                unit = sensor_config["unit"]
                value = generate_value(metric_type, rng)

                reading = {
                    "measurement_id": create_measurement_id(
                        station_id=station_id,
                        sensor_id=sensor_id,
                        metric_type=metric_type,
                        timestamp=timestamp,
                    ),
                    "sensor_id": sensor_id,
                    "station_id": station_id,
                    "timestamp": timestamp.isoformat(),
                    "location": location,
                    "metric_type": metric_type,
                    "value": value,
                    "unit": unit,
                    "status": calculate_status(metric_type, value),
                    "quality_flag": "VALID",
                    "source": "sensor_simulator",
                }

                readings.append(reading)

    return readings


def readings_for_day(day: date) -> list[dict]:
    # The demo day retains its original seed even when selected explicitly.
    return generate_sensor_readings(
        start_time=datetime.combine(day, time.min, tzinfo=UTC),
        seed=RANDOM_SEED if day == FIXED_DAY else day.toordinal(),
    )


def write_readings_to_csv(readings: list[dict], output_file: Path = OUTPUT_FILE) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open(mode="w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(readings)


def main() -> None:
    day = parse_day("Export a preview of the simulated UTC day.")
    readings = readings_for_day(day)
    write_readings_to_csv(readings)

    warning_count = sum(1 for reading in readings if reading["status"] == "WARNING")
    critical_count = sum(1 for reading in readings if reading["status"] == "CRITICAL")

    print("Municipal sensor data generated successfully.")
    print(f"UTC day: {day}")
    print(f"Output file: {OUTPUT_FILE}")
    print(f"Total records: {len(readings)}")
    print(f"Warning records: {warning_count}")
    print(f"Critical records: {critical_count}")
    print(f"First timestamp: {readings[0]['timestamp']}")
    print(f"First measurement ID: {readings[0]['measurement_id']}")


if __name__ == "__main__":
    main()
