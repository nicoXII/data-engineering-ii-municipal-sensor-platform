"""Synthetic neighbourhoods for capacity and hourly reporting experiments.

Station numbers are stable when extending the city. All times are UTC.
Temperatures are illustrative and do not estimate actual local conditions.
"""
from datetime import datetime
from math import cos, tau
from random import Random

from src.measurement_window import CITY_STATIONS, DEMO_STATIONS
from src.metric_rules import EXPECTED_UNITS

# Each of the four neighbourhood types has an offset and a third sensor.
# All sites also measure temperature and humidity.
ZONES = (
    ("City Centre", 2.0, "noise"),
    ("Park", -1.5, "fine_dust_pm25"),
    ("Industrial Area", 2.5, "smoke"),
    ("Residential District", 0.5, "co2"),
)


def city_stations(count: int) -> list[dict]:
    if not DEMO_STATIONS < count <= CITY_STATIONS:
        raise ValueError("The city scenario supports 5 to 28 stations.")
    stations = []
    for index in range(count):
        name, offset, extra = ZONES[index % len(ZONES)]
        site = f"CITY-{index + 1:02d}"
        stations.append({
            "station_id": site,
            "location": f"{name} {index // len(ZONES) + 1:02d}",
            "temperature_offset": offset,
            "sensors": {
                metric: {
                    "sensor_id": f"{site}-{metric}",
                    "unit": EXPECTED_UNITS[metric],
                }
                for metric in ("temperature", "humidity", extra)
            },
        })
    return stations


def city_value(metric: str, timestamp: datetime, offset: float, rng: Random) -> float:
    """Combine annual, multi-day and daily cycles with local variation."""
    hour = timestamp.hour + timestamp.minute / 60
    day = timestamp.toordinal() + hour / 24
    afternoon = cos(tau * (hour - 13) / 24)
    if metric == "temperature":
        summer = cos(tau * (timestamp.timetuple().tm_yday - 202) / 365.25)
        weather = 3.5 * cos(tau * day / 9)
        value = 14 + 12 * summer + 6 * afternoon + weather + offset + rng.uniform(-0.7, 0.7)
    elif metric == "humidity":
        value = 64 - 17 * afternoon - offset + rng.uniform(-4, 4)
    elif metric == "noise":
        value = 54 + 10 * afternoon + rng.uniform(-4, 14)
    elif metric == "fine_dust_pm25":
        value = 18 + 5 * afternoon + rng.uniform(-5, 12)
    elif metric == "smoke":
        value = rng.uniform(0, 3) if rng.random() > 0.01 else rng.uniform(6, 12)
    elif metric == "co2":
        value = 610 + 100 * afternoon + rng.uniform(-50, 320)
    else:
        raise ValueError(f"Unknown metric: {metric}")
    return round(value, 2)
