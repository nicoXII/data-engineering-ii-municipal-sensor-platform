import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import pandas as pd
import plotly.express as px
import streamlit as st

from src import config
from src.mongodb_client import MongoDBClient


st.set_page_config(
    page_title="Municipal Sensor Dashboard",
    layout="wide",
)


def load_collection_counts(client: MongoDBClient) -> dict[str, int]:
    return {
        "Validated measurements": client.count_documents(config.VALIDATED_COLLECTION),
        "Warning events": client.count_documents(config.WARNING_COLLECTION),
        "Failed measurements": client.count_documents(config.FAILED_COLLECTION),
        "Batch runs": client.count_documents(config.BATCH_RUN_COLLECTION),
        "Environmental summaries": client.count_documents(config.SUMMARY_COLLECTION),
    }


def load_warning_events(client: MongoDBClient) -> pd.DataFrame:
    documents = list(
        client.warning_events.find(
            {},
            {
                "_id": 0,
                "warning_id": 1,
                "station_id": 1,
                "location": 1,
                "metric_type": 1,
                "value": 1,
                "unit": 1,
                "warning_level": 1,
                "measurement_timestamp": 1,
                "created_at": 1,
            },
        )
    )

    return pd.DataFrame(documents)


def load_historical_averages(client: MongoDBClient) -> pd.DataFrame:
    pipeline = [
        {
            "$group": {
                "_id": {
                    "location": "$location",
                    "metric_type": "$metric_type",
                },
                "average_value": {"$avg": "$value"},
                "minimum_value": {"$min": "$value"},
                "maximum_value": {"$max": "$value"},
                "record_count": {"$sum": 1},
            }
        },
        {
            "$project": {
                "_id": 0,
                "location": "$_id.location",
                "metric_type": "$_id.metric_type",
                "average_value": {"$round": ["$average_value", 2]},
                "minimum_value": "$minimum_value",
                "maximum_value": "$maximum_value",
                "record_count": "$record_count",
            }
        },
        {"$sort": {"location": 1, "metric_type": 1}},
    ]

    return pd.DataFrame(list(client.validated_measurements.aggregate(pipeline)))


def load_failed_measurements(client: MongoDBClient) -> pd.DataFrame:
    documents = list(
        client.failed_measurements.find(
            {},
            {
                "_id": 0,
                "measurement_id": 1,
                "station_id": 1,
                "location": 1,
                "metric_type": 1,
                "value": 1,
                "quality_flag": 1,
                "validation_errors": 1,
                "source_row_number": 1,
                "source": 1,
            },
        )
    )

    return pd.DataFrame(documents)


def load_batch_runs(client: MongoDBClient) -> pd.DataFrame:
    documents = list(
        client.batch_runs.find(
            {},
            {
                "_id": 0,
                "batch_run_id": 1,
                "source": 1,
                "status": 1,
                "records_expected": 1,
                "records_processed": 1,
                "records_failed": 1,
                "batch_size": 1,
                "batch_count": 1,
                "started_at": 1,
                "finished_at": 1,
                "last_processed_measurement_id": 1,
                "error_message": 1,
            },
        ).sort("started_at", -1)
    )

    return pd.DataFrame(documents)


def render_collection_counts(counts: dict[str, int]) -> None:
    st.subheader("Collection Overview")

    columns = st.columns(len(counts))

    for column, (label, value) in zip(columns, counts.items()):
        column.metric(label=label, value=value)


def render_warning_dashboard(warning_df: pd.DataFrame) -> None:
    st.subheader("Warning Events")

    if warning_df.empty:
        st.info("No warning events found.")
        return

    col1, col2 = st.columns(2)

    warnings_by_location = (
        warning_df.groupby("location")
        .size()
        .reset_index(name="warning_count")
        .sort_values("warning_count", ascending=False)
    )

    warnings_by_metric = (
        warning_df.groupby("metric_type")
        .size()
        .reset_index(name="warning_count")
        .sort_values("warning_count", ascending=False)
    )

    with col1:
        fig_location = px.bar(
            warnings_by_location,
            x="location",
            y="warning_count",
            title="Warning Events by Location",
        )
        st.plotly_chart(fig_location, use_container_width=True)

    with col2:
        fig_metric = px.bar(
            warnings_by_metric,
            x="metric_type",
            y="warning_count",
            title="Warning Events by Metric",
        )
        st.plotly_chart(fig_metric, use_container_width=True)

    st.markdown("### Latest Warning Events")
    st.dataframe(
        warning_df.sort_values("measurement_timestamp", ascending=False).head(20),
        use_container_width=True,
    )


def render_historical_averages(averages_df: pd.DataFrame) -> None:
    st.subheader("Historical Averages for City Planners")

    if averages_df.empty:
        st.info("No historical averages available.")
        return

    fig = px.bar(
        averages_df,
        x="location",
        y="average_value",
        color="metric_type",
        barmode="group",
        title="Average Environmental Values by Location and Metric",
        hover_data=["minimum_value", "maximum_value", "record_count"],
    )

    st.plotly_chart(fig, use_container_width=True)

    st.dataframe(averages_df, use_container_width=True)


def render_failed_measurements(failed_df: pd.DataFrame) -> None:
    st.subheader("Failed Measurements and Data Quality Issues")

    if failed_df.empty:
        st.success("No failed measurements found.")
        return

    st.warning(f"{len(failed_df)} failed measurements found.")

    st.dataframe(failed_df, use_container_width=True)


def render_batch_runs(batch_runs_df: pd.DataFrame) -> None:
    st.subheader("Batch Run Health")

    if batch_runs_df.empty:
        st.info("No batch runs found.")
        return

    st.dataframe(batch_runs_df, use_container_width=True)

    status_counts = (
        batch_runs_df.groupby("status")
        .size()
        .reset_index(name="count")
        .sort_values("count", ascending=False)
    )

    fig = px.bar(
        status_counts,
        x="status",
        y="count",
        title="Batch Runs by Status",
    )

    st.plotly_chart(fig, use_container_width=True)


def main() -> None:
    st.title("Municipal Environmental Sensor Dashboard")

    st.markdown(
        """
        This dashboard visualizes the MongoDB data produced by the revised Data Engineering II prototype.
        It demonstrates that the stored sensor data is accessible for warning support, city planning reports
        and data operations monitoring.
        """
    )

    client = MongoDBClient()

    try:
        client.ping()

        counts = load_collection_counts(client)
        warning_df = load_warning_events(client)
        averages_df = load_historical_averages(client)
        failed_df = load_failed_measurements(client)
        batch_runs_df = load_batch_runs(client)

        render_collection_counts(counts)

        st.divider()
        render_warning_dashboard(warning_df)

        st.divider()
        render_historical_averages(averages_df)

        st.divider()
        render_failed_measurements(failed_df)

        st.divider()
        render_batch_runs(batch_runs_df)

    finally:
        client.close()


if __name__ == "__main__":
    main()