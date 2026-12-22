"""Filesystem checks are independent of the Python host's disk usage."""
from unittest.mock import Mock

import pytest
from pymongo.errors import OperationFailure

from src.simulate_operational_failures import local_address
from src.storage_guard import MIB, LowStorageError, StorageCheckError, check_storage, free_bytes


@pytest.mark.parametrize("stats", [
    {}, {"fsTotalSize": 0, "fsUsedSize": 0}, {"fsTotalSize": 10, "fsUsedSize": 11},
    {"fsTotalSize": 10, "fsUsedSize": -1}, {"fsTotalSize": float("nan"), "fsUsedSize": 1},
    {"fsTotalSize": 100, "fsUsedSize": None},
])
def test_unusable_capacity_blocks_import(stats):
    with pytest.raises(StorageCheckError):
        free_bytes(stats)


@pytest.mark.parametrize("value", ["-1", "0", "1.5", ""])
def test_invalid_floor(monkeypatch, value):
    monkeypatch.setenv("MONGODB_MIN_FREE_MIB", value)
    with pytest.raises(StorageCheckError, match="positive"):
        check_storage(Mock())


def test_default_floor_boundary_and_dbpath(monkeypatch):
    monkeypatch.delenv("MONGODB_MIN_FREE_MIB", raising=False)
    client = Mock()
    command = client.client.local.command
    command.return_value = {"fsTotalSize": 4096 * MIB, "fsUsedSize": 2048 * MIB}
    assert check_storage(client) == 2048 * MIB
    command.assert_called_once_with("dbStats", scale=1)
    command.return_value["fsUsedSize"] += 1
    with pytest.raises(LowStorageError, match="2048 MiB required"):
        check_storage(client)
    monkeypatch.setenv("MONGODB_MIN_FREE_MIB", "1024")
    assert check_storage(client) == 2048 * MIB - 1
    with pytest.raises(LowStorageError):
        check_storage(client, minimum_mib=2048)


def test_lack_of_access_is_not_treated_as_free_space():
    client = Mock()
    client.client.local.command.side_effect = OperationFailure("access denied")
    with pytest.raises(StorageCheckError, match="permissions"):
        check_storage(client)


@pytest.mark.parametrize("uri", [
    "mongodb+srv://example.org/", "mongodb://example.org:27017",
    "mongodb://localhost:27017,127.0.0.1:27018/", "mongodb://localhost/?replicaSet=rs0",
])
def test_drill_rejects_non_local_or_cluster_endpoints(uri):
    with pytest.raises(ValueError):
        local_address(uri)
