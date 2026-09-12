from typing import Any


def create_batches(
    records: list[dict[str, Any]],
    batch_size: int,
) -> list[list[dict[str, Any]]]:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than 0.")

    return [
        records[start_index : start_index + batch_size]
        for start_index in range(0, len(records), batch_size)
    ]


def count_batches(records: list[dict[str, Any]], batch_size: int) -> int:
    if batch_size <= 0:
        raise ValueError("batch_size must be greater than 0.")

    if not records:
        return 0

    return (len(records) + batch_size - 1) // batch_size