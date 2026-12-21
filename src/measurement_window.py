"""One reproducible UTC day for the simulator, batch loader and warning replay."""
import argparse
from datetime import UTC, date, datetime, timedelta

FIXED_DAY = date(2026, 8, 23)


def resolve_day(mode: str, selected: date | None, today: date) -> date:
    if mode == "fixed":
        if selected is not None:
            raise ValueError("--date requires --mode new-batch")
        return FIXED_DAY

    day = selected or today - timedelta(days=1)
    if day >= today:
        raise ValueError("Choose a completed UTC day before today.")
    return day


def parse_day(description: str) -> date:
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--mode", choices=["fixed", "new-batch"], default="fixed")
    parser.add_argument("--date", type=date.fromisoformat, help="Completed UTC day (YYYY-MM-DD)")
    args = parser.parse_args()
    try:
        return resolve_day(args.mode, args.date, datetime.now(UTC).date())
    except ValueError as exc:
        parser.error(str(exc))
