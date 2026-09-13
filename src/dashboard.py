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


def get_sorted_unique_values(dataframe: pd.DataFrame, column_name: str) -> list[str]:
    if dataframe.empty or column_name not in dataframe.columns:
        return []

    return sorted(dataframe[column_name].dropna().unique().tolist())


def apply_warning_filters(
    warning_df: pd.DataFrame,
    selected_locations: list[str],
    selected_metrics: list[str],
    selected_warning_levels: list[str],
) -> pd.DataFrame:
    filtered_df = warning_df.copy()

    if not filtered_df.empty and selected_locations:
        filtered_df = filtered_df[filtered_df["location"].isin(selected_locations)]

    if not filtered_df.empty and selected_metrics:
        filtered_df = filtered_df[filtered_df["metric_type"].isin(selected_metrics)]

    if not filtered_df.empty and selected_warning_levels:
        filtered_df = filtered_df[
            filtered_df["warning_level"].isin(selected_warning_levels)
        ]

    return filtered_df


def apply_average_filters(
    averages_df: pd.DataFrame,
    selected_locations: list[str],
    selected_metrics: list[str],
) -> pd.DataFrame:
    filtered_df = averages_df.copy()

    if not filtered_df.empty and selected_locations:
        filtered_df = filtered_df[filtered_df["location"].isin(selected_locations)]

    if not filtered_df.empty and selected_metrics:
        filtered_df = filtered_df[filtered_df["metric_type"].isin(selected_metrics)]

    return filtered_df


def apply_failed_measurement_filters(
    failed_df: pd.DataFrame,
    selected_locations: list[str],
    selected_metrics: list[str],
) -> pd.DataFrame:
    filtered_df = failed_df.copy()

    if not filtered_df.empty and selected_locations and "location" in filtered_df:
        filtered_df = filtered_df[filtered_df["location"].isin(selected_locations)]

    if not filtered_df.empty and selected_metrics and "metric_type" in filtered_df:
        filtered_df = filtered_df[filtered_df["metric_type"].isin(selected_metrics)]

    return filtered_df


def apply_batch_run_filters(
    batch_runs_df: pd.DataFrame,
    selected_batch_statuses: list[str],
) -> pd.DataFrame:
    filtered_df = batch_runs_df.copy()

    if not filtered_df.empty and selected_batch_statuses:
        filtered_df = filtered_df[filtered_df["status"].isin(selected_batch_statuses)]

    return filtered_df


def render_sidebar_filters(
    warning_df: pd.DataFrame,
    averages_df: pd.DataFrame,
    failed_df: pd.DataFrame,
    batch_runs_df: pd.DataFrame,
) -> tuple[list[str], list[str], list[str], list[str]]:
    st.sidebar.header("Dashboard Filters")

    if st.sidebar.button("Refresh data"):
        st.rerun()

    all_locations = sorted(
        set(get_sorted_unique_values(warning_df, "location"))
        | set(get_sorted_unique_values(averages_df, "location"))
        | set(get_sorted_unique_values(failed_df, "location"))
    )

    all_metrics = sorted(
        set(get_sorted_unique_values(warning_df, "metric_type"))
        | set(get_sorted_unique_values(averages_df, "metric_type"))
        | set(get_sorted_unique_values(failed_df, "metric_type"))
    )

    all_warning_levels = get_sorted_unique_values(warning_df, "warning_level")
    all_batch_statuses = get_sorted_unique_values(batch_runs_df, "status")

    selected_locations = st.sidebar.multiselect(
        "Locations",
        options=all_locations,
        default=all_locations,
    )

    selected_metrics = st.sidebar.multiselect(
        "Metrics",
        options=all_metrics,
        default=all_metrics,
    )

    selected_warning_levels = st.sidebar.multiselect(
        "Warning levels",
        options=all_warning_levels,
        default=all_warning_levels,
    )

    selected_batch_statuses = st.sidebar.multiselect(
        "Batch statuses",
        options=all_batch_statuses,
        default=all_batch_statuses,
    )

    return (
        selected_locations,
        selected_metrics,
        selected_warning_levels,
        selected_batch_statuses,
    )


def render_collection_counts(
    counts: dict[str, int],
    filtered_warning_count: int,
    filtered_failed_count: int,
    filtered_batch_run_count: int,
) -> None:
    st.subheader("Collection Overview")

    columns = st.columns(5)

    columns[0].metric(
        label="Validated measurements",
        value=counts["Validated measurements"],
    )
    columns[1].metric(
        label="Warning events",
        value=counts["Warning events"],
        delta=f"filtered: {filtered_warning_count}",
    )
    columns[2].metric(
        label="Failed measurements",
        value=counts["Failed measurements"],
        delta=f"filtered: {filtered_failed_count}",
    )
    columns[3].metric(
        label="Batch runs",
        value=counts["Batch runs"],
        delta=f"filtered: {filtered_batch_run_count}",
    )
    columns[4].metric(
        label="Environmental summaries",
        value=counts["Environmental summaries"],
    )


def render_warning_dashboard(warning_df: pd.DataFrame) -> None:
    st.subheader("Warning Events")

    if warning_df.empty:
        st.info("No warning events found for the selected filters.")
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
        warning_df.sort_values("measurement_timestamp", ascending=False).head(25),
        use_container_width=True,
    )


def render_historical_averages(averages_df: pd.DataFrame) -> None:
    st.subheader("Historical Averages for City Planners")

    if averages_df.empty:
        st.info("No historical averages available for the selected filters.")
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
        st.success("No failed measurements found for the selected filters.")
        return

    st.warning(f"{len(failed_df)} failed measurements found for the selected filters.")

    st.dataframe(failed_df, use_container_width=True)


def render_batch_runs(batch_runs_df: pd.DataFrame) -> None:
    st.subheader("Batch Run Health")

    if batch_runs_df.empty:
        st.info("No batch runs found for the selected filters.")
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

        (
            selected_locations,
            selected_metrics,
            selected_warning_levels,
            selected_batch_statuses,
        ) = render_sidebar_filters(
            warning_df=warning_df,
            averages_df=averages_df,
            failed_df=failed_df,
            batch_runs_df=batch_runs_df,
        )

        filtered_warning_df = apply_warning_filters(
            warning_df=warning_df,
            selected_locations=selected_locations,
            selected_metrics=selected_metrics,
            selected_warning_levels=selected_warning_levels,
        )

        filtered_averages_df = apply_average_filters(
            averages_df=averages_df,
            selected_locations=selected_locations,
            selected_metrics=selected_metrics,
        )

        filtered_failed_df = apply_failed_measurement_filters(
            failed_df=failed_df,
            selected_locations=selected_locations,
            selected_metrics=selected_metrics,
        )

        filtered_batch_runs_df = apply_batch_run_filters(
            batch_runs_df=batch_runs_df,
            selected_batch_statuses=selected_batch_statuses,
        )

        render_collection_counts(
            counts=counts,
            filtered_warning_count=len(filtered_warning_df),
            filtered_failed_count=len(filtered_failed_df),
            filtered_batch_run_count=len(filtered_batch_runs_df),
        )

        st.divider()
        render_warning_dashboard(filtered_warning_df)

        st.divider()
        render_historical_averages(filtered_averages_df)

        st.divider()
        render_failed_measurements(filtered_failed_df)

        st.divider()
        render_batch_runs(filtered_batch_runs_df)

    finally:
        client.close()


if __name__ == "__main__":
    main()