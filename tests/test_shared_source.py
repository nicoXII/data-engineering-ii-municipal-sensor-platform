from datetime import date, timedelta

import pytest

from src.data_validator import validate_record
from src.measurement_window import FIXED_DAY, resolve_day
from src.sensor_simulator import readings_for_day
from src.stream_warning_processor import detect_warning_events
from src.verify_warning_consistency import compare


def test_new_batch_uses_previous_complete_day_in_utc():
    today = date(2026, 9, 1)
    day = resolve_day("new-batch", None, today)
    assert day == date(2026, 8, 31)
    rows = readings_for_day(day)
    assert rows[0]["timestamp"] == "2026-08-31T00:00:00+00:00"
    assert rows[-1]["timestamp"] == "2026-08-31T23:45:00+00:00"
    assert rows == readings_for_day(resolve_day("new-batch", day, today))
    assert {r["measurement_id"] for r in rows}.isdisjoint(
        r["measurement_id"] for r in readings_for_day(day - timedelta(days=1))
    )


def test_reject_incomplete_day_and_ambiguous_fixed_date():
    with pytest.raises(ValueError):
        resolve_day("new-batch", FIXED_DAY, FIXED_DAY)
    with pytest.raises(ValueError):
        resolve_day("fixed", FIXED_DAY, FIXED_DAY)


@pytest.mark.parametrize("change", [
    {"value": 41.0, "status": "OK"},
    {"unit": "ppm"}, {"value": float("nan")}, {"value": True},
    {"quality_flag": "FAILED"}, {"quality_flag": "SUSPECT"}, {"status": "INVALID"},
])
def test_bad_temperature_does_not_enter_shared_source(change):
    row = readings_for_day(FIXED_DAY)[0]
    assert not validate_record({**row, **change})[0]


def test_consistency_check_catches_missing_changed_duplicate_and_extra_warnings():
    readings = readings_for_day(FIXED_DAY)
    warnings = detect_warning_events(readings)
    assert len(warnings) == 389
    wrong = {**warnings[1], "value": -1}
    extra = {**warnings[2], "measurement_id": "unrelated"}
    result = compare(readings, [wrong, *warnings[2:], warnings[2], extra])
    for key in ("missing", "mismatched", "duplicates", "unexpected"):
        assert result[key] == 1
