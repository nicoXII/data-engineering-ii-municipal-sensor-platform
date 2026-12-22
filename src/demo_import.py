"""Load and verify one reproducible day in the dedicated Compose demo."""
from src import config
from src.batch_pipeline import load_day
from src.measurement_window import FIXED_DAY
from src.mongodb_client import MongoDBClient
from src.verify_warning_consistency import verify_day


def main():
    if config.MONGODB_DATABASE != "municipal_p2_demo":
        raise SystemExit("Use the dedicated municipal_p2_demo database.")
    load_day(FIXED_DAY, 28)
    client = MongoDBClient()
    try:
        counts = [collection.count_documents({}) for collection in (
            client.raw_measurements, client.validated_measurements,
            client.warning_events, client.failed_measurements,
        )]
        result = verify_day(client, FIXED_DAY)
        if counts != [8064, 8064, 691, 0] or result != {
            "readings": 8064, "expected": 691, "missing": 0, "unexpected": 0,
            "mismatched": 0, "duplicates": 0, "invalid": 0,
        }:
            raise SystemExit(f"Demo verification failed. Counts {counts}, checks {result}")
        print("Raw: 8064 | Validated: 8064 | Warnings: 691 | Rejected: 0")
        print("Automatic sample import and warning verification: PASS")
    finally:
        client.close()


if __name__ == "__main__":
    main()
