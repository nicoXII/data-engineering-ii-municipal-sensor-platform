"""Reproduce a one-hour loss of temperature input without modifying MongoDB."""
import csv
from datetime import UTC, date, datetime, timedelta
from filecmp import cmp
from pathlib import Path
from tempfile import TemporaryDirectory

from src.hourly_temperature import export
from src.measurement_window import Simulation
from src.mongodb_client import MongoDBClient

PLAN = Simulation(date(2026, 7, 1), 62, 28)
STATION = "CITY-07"
START = datetime(2026, 7, 20, 13, tzinfo=UTC)
SLOTS = {(START + timedelta(minutes=m)).isoformat() for m in (0, 15, 30, 45)}
REPORT = Path("data/processed/sensor_outage_CITY-07_2026-07-20_13UTC.txt")


class OutageView:
    """Withhold only the selected sensor's four records at the reporting boundary."""

    def __init__(self, source):
        self.source = source
        self.hidden = []

    def find(self, query, projection):
        for row in self.source.find(query, projection):
            if (row["station_id"] == STATION
                    and row["sensor_id"] == f"{STATION}-temperature"
                    and row["metric_type"] == "temperature"
                    and row["timestamp"] in SLOTS):
                self.hidden.append(row["timestamp"])
                continue
            yield row


def check(condition, message):
    if not condition:
        raise ValueError(message)


def inspect_case(result, gap):
    totals, detail, profile = result
    expected = PLAN.days * PLAN.stations * 24
    counts = (totals["readings"], totals["complete"], totals["incomplete"], totals["comparable"])
    target = (4 * expected - 4 * gap, expected - gap, gap, expected - PLAN.stations * gap)
    check(counts == target, f"Unexpected counts {counts}, expected {target}. Check the summer database.")
    with detail.open(encoding="utf-8", newline="") as file:
        hour = [r for r in csv.DictReader(file) if r["hour_utc"] == START.isoformat()]
    check(len(hour) == PLAN.stations, "Missing station-hour rows.")
    for row in hour:
        missing = gap and row["station_id"] == STATION
        check(row["complete"] == str(not missing) and row["comparable"] == str(not gap),
              "Incorrect coverage flag.")
        check(row["missing_minutes"] == ("00|15|30|45" if missing else "")
              and bool(row["mean_c"]) == (not missing), "Unexpected mean or missing-slot list.")
    with profile.open(encoding="utf-8", newline="") as file:
        profiles = list(csv.DictReader(file))
    check(len(profiles) == 24 * PLAN.stations, "Missing profile rows.")
    for row in profiles:
        excluded = int(gap and row["utc_hour"] == START.strftime("%H:00"))
        check(int(row["excluded_days"]) == excluded
              and int(row["comparable_days"]) == PLAN.days - excluded, "Mismatched profile dates.")
    event = next(r for r in hour if r["station_id"] == STATION)
    matched = next(r for r in profiles if r["station_id"] == STATION
                   and r["utc_hour"] == START.strftime("%H:00"))
    return (f"{counts[0]} | {counts[1]} | {counts[2]} | {counts[3]} | "
            f"{event['mean_c'] or 'MISSING'} | {matched['comparable_days']} | {matched['mean_c']}")


def simulate(collection):
    """Run the same exporter three times on a stable, already imported summer sample."""
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        print("1/3 Checking the complete summer sample...", flush=True)
        baseline = export(collection, PLAN, root / "baseline")
        normal = inspect_case(baseline, False)
        print("2/3 Withholding four readings at CITY-07...", flush=True)
        view = OutageView(collection)
        outage = export(view, PLAN, root / "outage")
        check(len(view.hidden) == 4 and set(view.hidden) == SLOTS, "Unexpected withheld slots.")
        failed = inspect_case(outage, True)
        print("3/3 Reading the original data again...", flush=True)
        replay = export(collection, PLAN, root / "replay")
        restored = inspect_case(replay, False)
        check(all(cmp(a, b, shallow=False) for a, b in zip(baseline[1:], replay[1:])),
              "Replay differs from baseline. Check for concurrent writes.")
    return "\n".join([
        "Hourly temperature outage simulation | CITY-07 | 20 July 2026 | 13:00 to 14:00 UTC",
        "Case | Readings | Complete | Incomplete | Comparable | Hour C | Matched days | Profile C",
        f"Baseline | {normal}", f"Outage | {failed}", f"Replay | {restored}",
        "Withheld minutes: 00, 15, 30, 45",
        "Outage completeness: FAIL (expected)",
        "Both replay CSVs match baseline byte for byte: PASS",
        "Read-only reporting simulation: PASS", "",
    ])


def main():
    client = MongoDBClient()
    try:
        client.ping()
        print(f"Database: {client.database.name}")
        report = simulate(client.validated_measurements)
    except ValueError as exc:
        raise SystemExit(f"Simulation stopped: {exc}") from exc
    finally:
        client.close()
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(report, encoding="utf-8")
    print(report, end="")
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
