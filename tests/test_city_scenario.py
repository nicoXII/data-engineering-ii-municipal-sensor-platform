"""Reproducibility, coverage and time boundaries for the city scenario."""
import csv
import sys
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta

import pytest

from src import sensor_simulator
from src.data_validator import validate_record
from src.measurement_window import FIXED_DAY, parse_simulation
from src.sensor_simulator import readings_for_day


def test_city_has_all_quarter_hours_and_three_sensors_per_station():
    rows = readings_for_day(FIXED_DAY, 28)
    assert len(rows) == len({row["measurement_id"] for row in rows}) == 8064
    slots = defaultdict(set)
    metrics = defaultdict(set)
    for row in rows:
        assert validate_record(row) == (True, [])
        slots[row["sensor_id"]].add(datetime.fromisoformat(row["timestamp"]))
        metrics[row["station_id"]].add(row["metric_type"])
    start = datetime(2026, 8, 23, tzinfo=UTC)
    expected = {start + timedelta(minutes=15 * n) for n in range(96)}
    assert len(slots) == 84
    assert all(times == expected for times in slots.values())
    assert len(metrics) == 28
    assert all(len(group) == 3 for group in metrics.values())
    assert Counter(m for group in metrics.values() for m in group) == {
        "temperature": 28, "humidity": 28, "noise": 7, "fine_dust_pm25": 7,
        "smoke": 7, "co2": 7,
    }


def test_city_replays_and_keeps_existing_sites_stable():
    rows = readings_for_day(FIXED_DAY, 28)
    assert rows == readings_for_day(FIXED_DAY, 28)
    small = readings_for_day(FIXED_DAY, 5)
    sites = {row["station_id"] for row in small}
    assert [row for row in rows if row["station_id"] in sites] == small
    assert sites.isdisjoint(row["station_id"] for row in readings_for_day(FIXED_DAY))


def test_city_temperature_has_daily_and_seasonal_variation():
    def temperatures(day):
        return [r["value"] for r in readings_for_day(day, 5)
                if r["station_id"] == "CITY-01" and r["metric_type"] == "temperature"]

    summer, winter = temperatures(date(2026, 7, 1)), temperatures(date(2026, 1, 1))
    assert summer[13 * 4] > summer[4]
    assert summer[13 * 4] > winter[13 * 4]


def test_two_day_csv_matches_single_day_sources(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["test", "--stations", "28", "--days", "2",
                                     "--mode", "new-batch", "--date", "2026-07-01"])
    sensor_simulator.main()
    path, = list((tmp_path / "data/raw").glob("*.csv"))
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        for day in (date(2026, 7, 1), date(2026, 7, 2)):
            for row in readings_for_day(day, 28):
                assert next(reader) == {k: str(v) for k, v in row.items()}
        assert next(reader, None) is None


def test_reference_window_contains_62_complete_days(monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test", "--stations", "28", "--days", "62",
                                     "--mode", "new-batch", "--date", "2026-07-01"])
    plan = parse_simulation("test")
    dates = list(plan.dates())
    assert (dates[0], dates[-1]) == (date(2026, 7, 1), date(2026, 8, 31))
    assert len(set(dates)) == len(dates) == 62
    assert len(readings_for_day(dates[0], plan.stations)) * len(dates) == 499968


@pytest.mark.parametrize("args", [
    ["--stations", "3"], ["--stations", "29"], ["--days", "0"],
    ["--mode", "new-batch", "--date", "9999-12-31"],
    ["--mode", "new-batch", "--date", "2026-01-01", "--days", "9999999"],
])
def test_bad_plan_fails_before_output(args, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["test", *args])
    with pytest.raises(SystemExit) as exc:
        parse_simulation("test")
    assert exc.value.code == 2
