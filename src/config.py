import os
from dotenv import load_dotenv

load_dotenv()

MONGODB_URI = os.getenv("MONGODB_URI")
MONGODB_DATABASE = os.getenv("MONGODB_DATABASE")

RAW_COLLECTION = os.getenv("RAW_COLLECTION", "raw_measurements")
VALIDATED_COLLECTION = os.getenv("VALIDATED_COLLECTION", "validated_measurements")
FAILED_COLLECTION = os.getenv("FAILED_COLLECTION", "failed_measurements")
WARNING_COLLECTION = os.getenv("WARNING_COLLECTION", "warning_events")
BATCH_RUN_COLLECTION = os.getenv("BATCH_RUN_COLLECTION", "batch_runs")
SUMMARY_COLLECTION = os.getenv("SUMMARY_COLLECTION", "environmental_summaries")

BATCH_SIZE = int(os.getenv("BATCH_SIZE", "1000"))


def validate_config() -> None:
    required_values = {
        "MONGODB_URI": MONGODB_URI,
        "MONGODB_DATABASE": MONGODB_DATABASE,
    }

    missing_values = [key for key, value in required_values.items() if not value]

    if missing_values:
        raise ValueError(
            f"Missing required environment variables: {', '.join(missing_values)}"
        )

    if BATCH_SIZE <= 0:
        raise ValueError("BATCH_SIZE must be greater than 0.")