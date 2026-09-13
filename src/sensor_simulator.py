import argparse
import csv
import random
from datetime import UTC, datetime, timedelta
from pathlib import Path


OUTPUT_FILE = Path("data/raw/municipal_sensor_readings.csv")
RANDOM_SEED = 42

STATIONS = [
    {
        "station_id": "STATION-CENTRAL-01",
        "location": "City Centre",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-001", "unit": "C"},
            "humidity": {"sensor_id": "HUM-001", "unit": "%"},
            "smoke": {"sensor_id": "SMOKE-001", "unit": "ppm"},
        },
    },
    {
        "station_id": "STATION-PARK-01",
        "location": "Central Park",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-002", "unit": "C"},
            "humidity": {"sensor_id": "HUM-002", "unit": "%"},
            "noise": {"sensor_id": "NOISE-001", "unit": "dB"},
        },
    },
    {
        "station_id": "STATION-INDUSTRIAL-01",
        "location": "Industrial Area",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-003", "unit": "C"},
            "co2": {"sensor_id": "CO2-001", "unit": "ppm"},
            "fine_dust_pm25": {"sensor_id": "PM25-001", "unit": "µg/m3"},
        },
    },
    {
        "station_id": "STATION-RESIDENTIAL-01",
        "location": "Residential District",
        "sensors": {
            "temperature": {"sensor_id": "TEMP-004", "unit": "C"},
            "humidity": {"sensor_id": "HUM-003", "unit": "%"},
            "noise": {"sensor_id": "NOISE-002", "unit": "dB"},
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


WARNING_THRESHOLDS = {
    "temperature": {"warning": 35.0, "critical": 40.0},
    "smoke": {"warning": 6.0, "critical": 10.0},
    "co2": {"warning": 1000.0, "critical": 1500.0},
    "fine_dust_pm25": {"warning": 50.0, "critical": 75.0},
    "noise": {"warning": 75.0, "critical": 90.0},
    "humidity": {"warning": 75.0, "critical": 82.0},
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


def calculate_status(metric_type: str, value: float) -> str:
    thresholds = WARNING_THRESHOLDS[metric_type]

    if value >= thresholds["critical"]:
        return "CRITICAL"

    if value >= thresholds["warning"]:
        return "WARNING"

    return "OK"


def create_measurement_id(
    station_id: str,
    sensor_id: str,
    metric_type: str,
    timestamp: datetime,
) -> str:
    timestamp_part = timestamp.strftime("%Y%m%dT%H%M%S")
    return f"{station_id}_{sensor_id}_{metric_type}_{timestamp_part}"


def generate_value(metric_type: str) -> float:
    lower, upper = METRIC_RANGES[metric_type]
    return round(random.uniform(lower, upper), 2)


def generate_sensor_readings(
    hours: int = 24,
    interval_minutes: int = 15,
    start_time: datetime | None = None,
    fixed_seed: bool = True,
) -> list[dict]:
    if fixed_seed:
        random.seed(RANDOM_SEED)
    else:
        random.seed()

    if start_time is None:
        start_time = datetime(2026, 8, 23, 0, 0, 0)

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
                value = generate_value(metric_type)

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

def get_current_batch_start_time() -> datetime:
    now = datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    return now

def write_readings_to_csv(readings: list[dict], output_file: Path = OUTPUT_FILE) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)

    with output_file.open(mode="w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=FIELDNAMES)
        writer.writeheader()
        writer.writerows(readings)


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate municipal environmental sensor readings."
    )
    parser.add_argument(
        "--mode",
        choices=["fixed", "new-batch"],
        default="fixed",
        help="Generation mode. 'fixed' creates deterministic demo data. "
        "'new-batch' creates data for a current timestamp window.",
    )

    args = parser.parse_args()

    if args.mode == "fixed":
        readings = generate_sensor_readings(
            start_time=datetime(2026, 8, 23, 0, 0, 0),
            fixed_seed=True,
        )
    else:
        readings = generate_sensor_readings(
            start_time=get_current_batch_start_time(),
            fixed_seed=False,
        )

    write_readings_to_csv(readings)

    warning_count = sum(1 for reading in readings if reading["status"] == "WARNING")
    critical_count = sum(1 for reading in readings if reading["status"] == "CRITICAL")

    print("Municipal sensor data generated successfully.")
    print(f"Mode: {args.mode}")
    print(f"Output file: {OUTPUT_FILE}")
    print(f"Total records: {len(readings)}")
    print(f"Warning records: {warning_count}")
    print(f"Critical records: {critical_count}")
    print(f"First timestamp: {readings[0]['timestamp']}")
    print(f"First measurement ID: {readings[0]['measurement_id']}")


if __name__ == "__main__":
    main()