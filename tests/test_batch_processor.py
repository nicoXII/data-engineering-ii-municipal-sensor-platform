import pytest

from src.batch_processor import create_batches, count_batches


def test_create_batches_splits_records_correctly():
    records = [{"id": index} for index in range(10)]

    batches = create_batches(records, batch_size=4)

    assert len(batches) == 3
    assert len(batches[0]) == 4
    assert len(batches[1]) == 4
    assert len(batches[2]) == 2


def test_create_batches_returns_empty_list_for_no_records():
    batches = create_batches([], batch_size=4)

    assert batches == []


def test_create_batches_rejects_invalid_batch_size():
    records = [{"id": 1}]

    with pytest.raises(ValueError, match="batch_size must be greater than 0"):
        create_batches(records, batch_size=0)


def test_count_batches_returns_expected_count():
    records = [{"id": index} for index in range(10)]

    assert count_batches(records, batch_size=4) == 3


def test_count_batches_returns_zero_for_empty_records():
    assert count_batches([], batch_size=4) == 0


def test_count_batches_rejects_invalid_batch_size():
    records = [{"id": 1}]

    with pytest.raises(ValueError, match="batch_size must be greater than 0"):
        count_batches(records, batch_size=0)