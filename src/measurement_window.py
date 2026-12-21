"""Resolve a reproducible UTC day or a sequence of completed UTC days."""
import argparse
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

FIXED_DAY = date(2026, 8, 23)
DEMO_STATIONS = 4
CITY_STATIONS = 28


@dataclass(frozen=True)
class Simulation:
    start: date
    days: int
    stations: int

    def dates(self):
        for offset in range(self.days):
            yield self.start + timedelta(days=offset)


def resolve_day(mode: str, selected: date | None, today: date) -> date:
    if mode == "fixed":
        if selected is not None:
            raise ValueError("--date requires --mode new-batch")
        return FIXED_DAY

    day = selected or today - timedelta(days=1)
    if day >= today:
        raise ValueError("Choose a completed UTC day before today.")
    return day


def _parser(description: str) -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--mode", choices=["fixed", "new-batch"], default="fixed")
    parser.add_argument("--date", type=date.fromisoformat, help="First completed UTC day (YYYY-MM-DD)")
    return parser


def parse_day(description: str) -> date:
    parser = _parser(description)
    args = parser.parse_args()
    try:
        return resolve_day(args.mode, args.date, datetime.now(UTC).date())
    except ValueError as exc:
        parser.error(str(exc))


def parse_simulation(description: str) -> Simulation:
    parser = _parser(description)
    parser.add_argument("--stations", type=int, default=DEMO_STATIONS,
                        help="4 for the original demo or 5–28 for the synthetic city")
    parser.add_argument("--days", type=int, default=1, help="Consecutive complete UTC days")
    args = parser.parse_args()
    today = datetime.now(UTC).date()
    if not DEMO_STATIONS <= args.stations <= CITY_STATIONS:
        parser.error("Choose between 4 and 28 stations.")
    if not 1 <= args.days < today.toordinal():
        parser.error("--days must be a positive number of available days.")
    try:
        start = resolve_day(args.mode, args.date, today)
    except ValueError as exc:
        parser.error(str(exc))
    if args.mode == "new-batch" and args.date is None:
        start = today - timedelta(days=args.days)
    if args.days > (today - start).days:
        parser.error("The whole period must precede today in UTC.")
    return Simulation(start, args.days, args.stations)
