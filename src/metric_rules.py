"""Shared units and illustrative simulator thresholds for this prototype."""

EXPECTED_UNITS = {
    "temperature": "C",
    "humidity": "%",
    "smoke": "ppm",
    "co2": "ppm",
    "fine_dust_pm25": "µg/m3",
    "noise": "dB",
}


WARNING_THRESHOLDS = {
    "temperature": {"warning": 35.0, "critical": 40.0},
    "smoke": {"warning": 6.0, "critical": 10.0},
    "co2": {"warning": 1000.0, "critical": 1500.0},
    "fine_dust_pm25": {"warning": 50.0, "critical": 75.0},
    "noise": {"warning": 75.0, "critical": 90.0},
    "humidity": {"warning": 75.0, "critical": 82.0},
}


def calculate_status(metric_type: str, value: float) -> str:
    thresholds = WARNING_THRESHOLDS[metric_type]

    if value >= thresholds["critical"]:
        return "CRITICAL"

    if value >= thresholds["warning"]:
        return "WARNING"

    return "OK"
