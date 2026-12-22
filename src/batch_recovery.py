"""One durable, fenced checkpoint per unfinished simulator day."""
import hashlib
import json
from datetime import UTC, datetime, timedelta

from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.write_concern import WriteConcern

from src import config
from src.metric_rules import WARNING_THRESHOLDS

LEASE_SECONDS = 60


class RecoveryError(RuntimeError):
    """The existing checkpoint cannot safely be reused."""


def fingerprint(records, rejected):
    """Prevent reusing a position in a different ordered input or destination."""
    payload = [records, rejected, WARNING_THRESHOLDS, config.RAW_COLLECTION,
               config.VALIDATED_COLLECTION, config.FAILED_COLLECTION, config.WARNING_COLLECTION]
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def lease_end(now):
    return now + timedelta(seconds=LEASE_SECONDS)


class DailyCheckpoint:
    def __init__(self, collection, state):
        self.collection = collection
        self.state = state

    @classmethod
    def acquire(cls, runs, source, run_id, records, rejected, batches, window):
        # The local MongoDB server uses a journal. Only unfinished runs carry this key.
        runs = runs.with_options(write_concern=WriteConcern(w=1, j=True))
        runs.create_index("resume_key", sparse=True, unique=True)
        signature = fingerprint(records, rejected)
        old = runs.find_one({"resume_key": source})
        now = datetime.now(UTC)
        if old is None:
            state = {
                "batch_run_id": run_id, "source": source, "resume_key": source,
                "window": window, "attempt": 1, "input_hash": signature,
                "status": "running", "started_at": now.isoformat(), "finished_at": None,
                "lease_until": lease_end(now), "error_message": None,
                "records_expected": len(records), "records_failed": len(rejected),
                "batch_size": config.BATCH_SIZE, "batch_count": len(batches),
                "inputs_stored": False, "last_confirmed_batch": 0,
                "records_processed": 0, "warning_count": 0, "last_processed_measurement_id": None,
            }
            try:
                runs.insert_one(state)
            except DuplicateKeyError as exc:
                raise RecoveryError("Another process claimed this day.") from exc
            return cls(runs, state)

        if old["batch_size"] != config.BATCH_SIZE or old["input_hash"] != signature:
            raise RecoveryError("Input, destination or batch size changed. Restore the original settings.")
        number = old["last_confirmed_batch"]
        if not 0 <= number <= len(batches) or old["batch_count"] != len(batches):
            raise RecoveryError("Invalid checkpoint position.")
        last_id = batches[number - 1][-1]["measurement_id"] if number else None
        if (old["last_processed_measurement_id"] != last_id
                or old["records_processed"] != sum(map(len, batches[:number]))
                or (number and not old["inputs_stored"])):
            raise RecoveryError("Checkpoint does not match the batch boundary.")

        # A failed run can resume immediately. After a hard stop, wait for the lease.
        state = runs.find_one_and_update(
            {"_id": old["_id"], "attempt": old["attempt"], "resume_key": source,
             "last_confirmed_batch": number,
             "$or": [{"status": "failed"}, {"status": "running", "lease_until": {"$lte": now}}]},
            {"$inc": {"attempt": 1},
             "$set": {"status": "running", "lease_until": lease_end(now),
                      "resumed_at": now.isoformat(), "resumed_after_batch": number,
                      "previous_status": old["status"], "error_message": None, "finished_at": None}},
            return_document=ReturnDocument.AFTER,
        )
        if state is None:
            raise RecoveryError("Day already active. Check the worker and retry after the lease expires.")
        return cls(runs, state)

    def update(self, fields, *, close=False):
        # Match the owner and previous boundary. An old worker cannot advance a new attempt.
        state = self.state
        query = {"batch_run_id": state["batch_run_id"], "attempt": state["attempt"],
                 "status": "running", "last_confirmed_batch": state["last_confirmed_batch"]}
        now = datetime.now(UTC)
        update = {"$set": dict(fields, updated_at=now.isoformat())}
        if close:
            update["$unset"] = {"lease_until": "", "resume_key": ""}
        else:
            update["$set"]["lease_until"] = lease_end(now)
        if self.collection.update_one(query, update).matched_count != 1:
            raise RecoveryError("Lost checkpoint ownership or stale batch position.")
        state.update(fields)

    def confirm(self, number, batch, warnings):
        if number != self.state["last_confirmed_batch"] + 1:
            raise RecoveryError("Cannot skip a batch.")
        self.update({"last_confirmed_batch": number,
                     "last_processed_measurement_id": batch[-1]["measurement_id"],
                     "records_processed": self.state["records_processed"] + len(batch),
                     "warning_count": self.state["warning_count"] + warnings})

    def finish(self):
        if self.state["last_confirmed_batch"] != self.state["batch_count"]:
            raise RecoveryError("Not all batches have been confirmed.")
        self.update({"status": "completed", "finished_at": datetime.now(UTC).isoformat()}, close=True)

    def fail(self, error):
        # Never roll back durable counts, even when an acknowledgement was lost.
        now = datetime.now(UTC).isoformat()
        self.update({"status": "failed", "error_message": type(error).__name__,
                     "last_error": type(error).__name__, "failed_at": now, "finished_at": now})
