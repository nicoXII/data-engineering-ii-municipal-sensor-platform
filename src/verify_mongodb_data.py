from pprint import pprint

from src import config
from src.mongodb_client import MongoDBClient


def print_section(title: str) -> None:
    print()
    print("=" * 80)
    print(title)
    print("=" * 80)


def print_collection_overview(
    client: MongoDBClient,
    collection_name: str,
    label: str,
) -> None:
    collection = client.database[collection_name]
    count = collection.count_documents({})

    print_section(label)
    print(f"Collection name: {collection_name}")
    print(f"Document count: {count}")

    example_document = collection.find_one({}, {"_id": 0})

    if example_document:
        print("Example document:")
        pprint(example_document)
    else:
        print("No example document available.")


def main() -> None:
    print("Starting MongoDB verification.")

    client = MongoDBClient()

    try:
        print(f"MongoDB ping: {client.ping()}")

        print_collection_overview(
            client=client,
            collection_name=config.RAW_COLLECTION,
            label="Raw measurements",
        )

        print_collection_overview(
            client=client,
            collection_name=config.VALIDATED_COLLECTION,
            label="Validated measurements",
        )

        print_collection_overview(
            client=client,
            collection_name=config.FAILED_COLLECTION,
            label="Failed measurements",
        )

        print_collection_overview(
            client=client,
            collection_name=config.WARNING_COLLECTION,
            label="Warning events",
        )

        print_collection_overview(
            client=client,
            collection_name=config.BATCH_RUN_COLLECTION,
            label="Batch runs",
        )

        print_collection_overview(
            client=client,
            collection_name=config.SUMMARY_COLLECTION,
            label="Environmental summaries",
        )

        print()
        print("MongoDB verification completed successfully.")

    finally:
        client.close()


if __name__ == "__main__":
    main()
    