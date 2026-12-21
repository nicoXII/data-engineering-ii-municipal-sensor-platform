"""Small tests of the read-only simulation. The full scenario uses the summer database."""
from datetime import timedelta

import pytest

from src import simulate_sensor_outage as outage
from src.measurement_window import Simulation
from src.sensor_simulator import readings_for_day


class Source:
    def __init__(self, rows):
        self.rows = rows

    def find(self, query, projection):
        for row in self.rows:
            if (row["metric_type"] == query["metric_type"]
                    and row["station_id"] in query["station_id"]["$in"]
                    and query["timestamp"]["$gte"] <= row["timestamp"] < query["timestamp"]["$lt"]):
                yield row


def test_filter_preserves_other_times_stations_and_metrics():
    class Reader:
        def find(self, query, projection):
            return iter(rows)

    rows = readings_for_day(outage.START.date(), 7)
    view = outage.OutageView(Reader())
    remaining = list(view.find({}, {}))
    assert len(remaining) == len(rows) - 4
    assert set(view.hidden) == outage.SLOTS
    assert all(r in remaining for r in rows if r["station_id"] == outage.STATION
               and r["timestamp"] in outage.SLOTS and r["metric_type"] != "temperature")


def test_two_day_outage_and_replay(monkeypatch):
    first = outage.START.date()
    monkeypatch.setattr(outage, "PLAN", Simulation(first, 2, 7))
    source = Source(readings_for_day(first, 7) + readings_for_day(first + timedelta(days=1), 7))
    report = outage.simulate(source)
    assert "Outage | 1340 | 335 | 1 | 329 | MISSING | 1 |" in report
    assert "Both replay CSVs match baseline byte for byte: PASS" in report


def test_incomplete_baseline_stops_the_experiment(monkeypatch):
    monkeypatch.setattr(outage, "PLAN", Simulation(outage.START.date(), 1, 7))
    with pytest.raises(ValueError, match="Unexpected counts"):
        outage.simulate(Source([]))
