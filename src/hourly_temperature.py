"""Read-only UTC temperature reports for the municipal planner."""
import csv
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from time import perf_counter

from src.city_scenario import city_stations
from src.data_validator import validate_record
from src.measurement_window import DEMO_STATIONS, Simulation, parse_simulation
from src.mongodb_client import MongoDBClient
from src.sensor_simulator import STATIONS

SLOTS = (0, 15, 30, 45)
DETAIL = ("station_id", "location", "hour_utc", "observations", "valid_slots",
          "missing_minutes", "duplicate_minutes", "off_grid", "invalid",
          "complete", "mean_c", "comparable")
PROFILE = ("station_id", "location", "utc_hour", "expected_days",
           "comparable_days", "excluded_days", "mean_c")


def station_registry(count: int) -> dict:
    """Use the configured network so a silent site still has expected hours."""
    sites = STATIONS if count == DEMO_STATIONS else city_stations(count)
    return {site["station_id"]: site for site in sites}


def minutes_text(minutes):
    return "|".join(f"{minute:02d}" for minute in sorted(minutes))


def summarise_hour(site, hour, records):
    """Only one valid reading in each exact slot qualifies for a mean."""
    expected_sensor = site["sensors"]["temperature"]["sensor_id"]
    seen = Counter()
    values = {}
    invalid = off_grid = 0
    for stamp, record in records:
        if stamp.minute not in SLOTS or stamp.second or stamp.microsecond:
            off_grid += 1
            continue
        seen[stamp.minute] += 1
        if (record.get("sensor_id") != expected_sensor
                or record.get("location") != site["location"]
                or not validate_record(record)[0]):
            invalid += 1
            continue
        values[stamp.minute] = Decimal(str(record["value"]))

    missing = set(SLOTS) - values.keys()
    duplicates = {m for m, n in seen.items() if n > 1}
    complete = not (missing or duplicates or off_grid or invalid)
    return {
        "station_id": site["station_id"], "location": site["location"],
        "hour_utc": hour.isoformat(), "observations": len(records),
        "valid_slots": len(values), "missing_minutes": minutes_text(missing),
        "duplicate_minutes": minutes_text(duplicates), "off_grid": off_grid,
        "invalid": invalid, "complete": complete,
        "mean_c": sum(values.values()) / len(SLOTS) if complete else None,
    }


def day_hours(day: date, sites: dict, records):
    """Emit every planned station-hour, including empty hours and empty days."""
    buckets = defaultdict(list)
    for record in records:
        if record.get("metric_type") != "temperature" or record.get("station_id") not in sites:
            continue
        stamp = datetime.fromisoformat(record["timestamp"])
        if stamp.utcoffset() != timedelta(0) or stamp.date() != day:
            raise ValueError(f"Expected a UTC timestamp on {day}. Check the source.")
        buckets[record["station_id"], stamp.hour].append((stamp, record))

    for h in range(24):
        hour = datetime(day.year, day.month, day.day, h, tzinfo=UTC)
        rows = [summarise_hour(site, hour, buckets[sid, h]) for sid, site in sites.items()]
        # Keep individual valid means, but compare only simultaneous coverage.
        comparable = all(row["complete"] for row in rows)
        for row in rows:
            row["comparable"] = comparable
            yield row


def temperature_records(collection, day, sites):
    # The simulator stores UTC ISO strings. The end boundary is exclusive.
    return collection.find({
        "metric_type": "temperature",
        "timestamp": {"$gte": day.isoformat(), "$lt": (day + timedelta(days=1)).isoformat()},
        "station_id": {"$in": list(sites)},
    }, {"_id": 0})


def export(collection, plan: Simulation, folder=Path("data/processed")):
    sites = station_registry(plan.stations)
    tag = f"{plan.stations}stations_{plan.start}_{plan.days}d.csv"
    details = folder / f"hourly_temperature_{tag}"
    profiles = folder / f"hourly_profile_{tag}"
    totals = Counter()
    sums, counts = defaultdict(Decimal), Counter()
    folder.mkdir(parents=True, exist_ok=True)
    # A failed database read must not replace a previously completed CSV.
    with TemporaryDirectory(dir=folder) as temp:
        staging = Path(temp)
        with (staging / details.name).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=DETAIL)
            writer.writeheader()
            for day in plan.dates():
                records = temperature_records(collection, day, sites)
                for row in day_hours(day, sites, records):
                    totals["readings"] += row["observations"]
                    totals["expected"] += 1
                    totals["complete" if row["complete"] else "incomplete"] += 1
                    if row["comparable"]:
                        totals["comparable"] += 1
                        key = (row["station_id"], row["hour_utc"][11:13])
                        sums[key] += row["mean_c"]
                        counts[key] += 1
                    writer.writerow(row)

        with (staging / profiles.name).open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=PROFILE)
            writer.writeheader()
            for sid, site in sites.items():
                for h in range(24):
                    key = (sid, f"{h:02d}")
                    n = counts[key]
                    writer.writerow({
                        "station_id": sid, "location": site["location"],
                        "utc_hour": f"{h:02d}:00", "expected_days": plan.days,
                        "comparable_days": n, "excluded_days": plan.days - n,
                        "mean_c": round(sums[key] / n, 4) if n else None,
                    })
        for path in (details, profiles):
            (staging / path.name).replace(path)
    return totals, details, profiles


def main():
    plan = parse_simulation("Check complete UTC temperature hours and export matched profiles.")
    client = MongoDBClient()
    try:
        client.ping()
        print(f"Database: {client.database.name}")
        print(f"First UTC day: {plan.start} | Days: {plan.days} | Stations: {plan.stations}")
        started = perf_counter()
        totals, details, profiles = export(client.validated_measurements, plan)
        elapsed = perf_counter() - started
    finally:
        client.close()
    print(f"Temperature readings: {totals['readings']}")
    print(f"Expected station-hours: {totals['expected']}")
    print(f"Complete station-hours: {totals['complete']}")
    print(f"Incomplete station-hours: {totals['incomplete']}")
    print(f"Comparable station-hours: {totals['comparable']}")
    print(f"Coverage: {100 * totals['complete'] / totals['expected']:.4f}%")
    print(f"Read, aggregate and export: {elapsed:.3f} seconds")
    print(f"Hourly detail: {details}")
    print(f"Matched profiles: {profiles}")
    if totals["incomplete"]:
        raise SystemExit("Completeness check failed. Inspect incomplete rows in the detail CSV.")
    print("Hourly completeness check passed.")


if __name__ == "__main__":
    main()
