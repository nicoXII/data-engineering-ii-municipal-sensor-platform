"""Check the filesystem of the standalone MongoDB server before ingestion."""
import math
import os

from pymongo.errors import OperationFailure

MIB = 1024**2
DEFAULT_MIN_FREE_MIB = 2048


class StorageCheckError(RuntimeError):
    """The loader cannot establish sufficient headroom for its next write."""


class LowStorageError(StorageCheckError):
    """The server reported less free space than the configured floor."""


def free_bytes(stats):
    total, used = stats.get("fsTotalSize"), stats.get("fsUsedSize")
    if (any(isinstance(n, bool) or not isinstance(n, (int, float))
            or not math.isfinite(n) for n in (total, used))
            or total <= 0 or not 0 <= used <= total):
        raise StorageCheckError("Missing or invalid MongoDB filesystem statistics. Import paused.")
    return int(total - used)


def check_storage(client, *, minimum_mib=1):
    try:
        floor = int(os.getenv("MONGODB_MIN_FREE_MIB", DEFAULT_MIN_FREE_MIB))
        if floor <= 0:
            raise ValueError
    except ValueError as exc:
        raise StorageCheckError("MONGODB_MIN_FREE_MIB must be a positive integer.") from exc
    floor = max(floor, minimum_mib)
    # An empty target can return 0/0. On this standalone server local shares its dbPath.
    try:
        stats = client.client.local.command("dbStats", scale=1)
    except OperationFailure as exc:
        raise StorageCheckError("Cannot read dbStats on local. Check MongoDB permissions.") from exc
    free = free_bytes(stats)
    if free < floor * MIB:
        raise LowStorageError(
            f"MongoDB storage low: {free // MIB} MiB free, {floor} MiB required. "
            "Pause imports, restore capacity and retry the same UTC day."
        )
    return free


if __name__ == "__main__":
    from src.mongodb_client import MongoDBClient

    client = MongoDBClient()
    try:
        available = check_storage(client)
        print(f"MongoDB filesystem: {available / MIB:.1f} MiB free")
        print("Storage check: PASS")
    finally:
        client.close()
