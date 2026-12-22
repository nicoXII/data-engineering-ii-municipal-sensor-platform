"""Small deterministic tests for input identity and checkpoint boundaries."""
import pytest

from src import config
from src.batch_recovery import DailyCheckpoint, RecoveryError, fingerprint


def test_fingerprint_covers_order_and_rejections():
    rows = [{"measurement_id": "A"}, {"measurement_id": "B"}]
    original = fingerprint(rows, [])
    assert fingerprint(list(reversed(rows)), []) != original
    assert fingerprint(rows, [rows[1]]) != original


def test_fingerprint_covers_collection_changes(monkeypatch):
    prior = fingerprint([], [])
    monkeypatch.setattr(config, "VALIDATED_COLLECTION", "another_target")
    assert fingerprint([], []) != prior


def test_checkpoint_cannot_skip_a_batch_or_finish_early():
    checkpoint = DailyCheckpoint(None, {"last_confirmed_batch": 1, "batch_count": 3})
    with pytest.raises(RecoveryError, match="skip"):
        checkpoint.confirm(3, [], 0)
    with pytest.raises(RecoveryError, match="Not all"):
        checkpoint.finish()
