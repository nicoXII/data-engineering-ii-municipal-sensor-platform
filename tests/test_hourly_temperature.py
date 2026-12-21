"""Quality gates for station-hour means and matched comparisons."""
from datetime import timedelta
from decimal import Decimal

import pytest

from src.hourly_temperature import day_hours, export, station_registry
from src.measurement_window import FIXED_DAY, Simulation
from src.sensor_simulator import generate_sensor_readings, readings_for_day


def first_hour():
    return [r for r in generate_sensor_readings(hours=1, station_count=28)
            if r["station_id"] == "CITY-01" and r["metric_type"] == "temperature"]


def first_result(rows):
    return next(day_hours(FIXED_DAY, station_registry(28), rows))


def test_unordered_slots_include_warning_and_critical_values():
    rows = first_hour()
    for row, (value, status) in zip(rows, [
        (21.01, "OK"), (35, "WARNING"), (41, "CRITICAL"), (25, "OK")
    ]):
        row.update(value=value, status=status)
    result = first_result(reversed(rows))
    assert result["complete"] and result["mean_c"] == Decimal("30.5025")
    assert result["observations"] == result["valid_slots"] == 4


def test_duplicate_cannot_replace_missing_quarter():
    rows = first_hour()
    rows[2] = {**rows[1], "measurement_id": "different-id"}
    result = first_result(rows)
    assert result["observations"] == 4 and result["valid_slots"] == 3
    assert result["missing_minutes"] == "30"
    assert result["duplicate_minutes"] == "15"
    assert not result["complete"] and result["mean_c"] is None


def test_extra_reading_disqualifies_otherwise_complete_hour():
    rows = first_hour()
    result = first_result(rows + [rows[-1]])
    assert result["duplicate_minutes"] == "45"
    assert result["mean_c"] is None


@pytest.mark.parametrize("timestamp", ["00:10:00", "00:15:01", "00:15:00.001"])
def test_off_grid_timestamp(timestamp):
    rows = first_hour()
    rows[1]["timestamp"] = f"{FIXED_DAY}T{timestamp}+00:00"
    result = first_result(rows)
    assert result["off_grid"] == 1 and result["missing_minutes"] == "15"
    assert result["mean_c"] is None


@pytest.mark.parametrize("change", [
    {"quality_flag": "FAILED"}, {"sensor_id": "other"}, {"unit": "F"},
    {"value": float("nan")}, {"value": 100}, {"value": 40.5, "status": "OK"},
])
def test_invalid_reading_cannot_contribute(change):
    rows = first_hour()
    rows[0].update(change)
    result = first_result(rows)
    assert result["invalid"] == 1 and result["missing_minutes"] == "00"
    assert not result["complete"] and result["mean_c"] is None


def test_absent_city_day_still_emits_all_expected_hours():
    rows = list(day_hours(FIXED_DAY, station_registry(28), []))
    assert len(rows) == 672
    assert all(r["missing_minutes"] == "00|15|30|45" and r["mean_c"] is None for r in rows)


def test_one_missing_hour_excludes_only_its_matching_time_from_comparisons():
    rows = [r for r in readings_for_day(FIXED_DAY, 28)
            if not (r["station_id"] == "CITY-02" and "T13:" in r["timestamp"])]
    result = list(day_hours(FIXED_DAY, station_registry(28), rows))
    assert sum(r["complete"] for r in result) == 671
    assert sum(r["comparable"] for r in result) == 644
    at_13 = [r for r in result if "T13:" in r["hour_utc"]]
    assert all(not r["comparable"] for r in at_13)
    assert sum(r["mean_c"] is not None for r in at_13) == 27


def test_demo_network_and_utc_boundaries():
    rows = list(day_hours(FIXED_DAY, station_registry(4), readings_for_day(FIXED_DAY)))
    assert len(rows) == 96 and all(r["comparable"] for r in rows)
    assert rows[-1]["hour_utc"] == "2026-08-23T23:00:00+00:00"
    with pytest.raises(ValueError, match="UTC"):
        first_result(readings_for_day(FIXED_DAY + timedelta(days=1), 28))


def test_failed_read_does_not_replace_previous_report(tmp_path):
    class Source:
        def find(self, query, projection):
            if query["timestamp"]["$gte"] != str(FIXED_DAY):
                raise RuntimeError("interrupted read")
            return readings_for_day(FIXED_DAY)

    plan = Simulation(FIXED_DAY, 2, 4)
    previous = tmp_path / "hourly_temperature_4stations_2026-08-23_2d.csv"
    previous.write_text("previous report")
    with pytest.raises(RuntimeError, match="interrupted"):
        export(Source(), plan, tmp_path)
    assert previous.read_text() == "previous report"
    assert list(tmp_path.iterdir()) == [previous]
