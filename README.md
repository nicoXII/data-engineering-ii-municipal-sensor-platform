# Municipal Environmental Sensor Data Platform

This repository contains a revised Data Engineering II prototype for Task 1.1.1: choosing a suitable database and storing sensor data in batches.

The project implements a municipal environmental sensor data platform with batch-based MongoDB storage, lightweight near-real-time warning support, data quality checks, recovery tracking, query access, reporting, automated tests and a small dashboard.

## 1. Project Purpose

The prototype is based on a municipal environmental monitoring scenario. A municipality collects environmental measurements from sensors distributed across different city locations. The data is intended to support two main use cases:

1. **Near-real-time warning support**  
   Warning-relevant sensor measurements are identified and written to a dedicated MongoDB collection. This output can later be used by a citizen-facing warning application.

2. **Batch-based historical storage and reporting**  
   Validated sensor measurements are stored in MongoDB in configurable batches. The stored data can be queried and summarized for long-term environmental reporting by city planners.

The system is not intended to be a full production platform. It is a local, reproducible prototype that demonstrates core data engineering concepts: ingestion, validation, batch processing, database storage, warning detection, failure handling, queryability, reporting, testing and dashboard-based access.

## 2. Architecture Overview

The project follows a lightweight Lambda-inspired architecture.

    Municipal sensor simulator
            ↓
    Generated environmental sensor readings
            ↓
    Validation and quality checks
            ↓
    ────────────────────────────────────────
    Path A: Near-real-time warning path
            ↓
    Warning detection
            ↓
    warning_events collection
            ↓
    Dashboard / future citizen-facing warning application

    Path B: Batch processing path
            ↓
    Batch grouping
            ↓
    Batch run tracking
            ↓
    validated_measurements collection
            ↓
    environmental_summaries collection
            ↓
    Planner report / dashboard / historical analysis

The batch path remains the core implementation focus for Task 1.1. The warning path is included because the assignment scenario refers to a future application that should warn citizens when recommended values are exceeded.

## 3. Technologies

| Technology     | Purpose                             |
| -------------- | ----------------------------------- |
| Python         | Main implementation language        |
| MongoDB        | Document-oriented NoSQL database    |
| Docker Compose | Local MongoDB container setup       |
| PyMongo        | Python client for MongoDB           |
| pandas         | Data handling for dashboard output  |
| Streamlit      | Lightweight dashboard               |
| Plotly         | Dashboard charts                    |
| pytest         | Automated tests                     |
| python-dotenv  | Environment variable handling       |
| Git / GitHub   | Version control and reproducibility |

## 4. Project Structure

    data-engineering-ii-municipal-sensor-platform/
    ├── data/
    │   ├── raw/
    │   ├── processed/
    │   └── failed/
    ├── docs/
    │   ├── evidence/
    │   ├── concept_1_1_1.md
    │   ├── operational_runbook.md
    │   └── ...
    ├── src/
    │   ├── __init__.py
    │   ├── batch_pipeline.py
    │   ├── batch_processor.py
    │   ├── batch_run_tracker.py
    │   ├── config.py
    │   ├── dashboard.py
    │   ├── data_validator.py
    │   ├── generate_planner_report.py
    │   ├── mongodb_client.py
    │   ├── query_environmental_data.py
    │   ├── sensor_simulator.py
    │   ├── simulate_failure_scenarios.py
    │   ├── stream_warning_processor.py
    │   └── verify_mongodb_data.py
    ├── tests/
    │   ├── test_batch_processor.py
    │   ├── test_data_validator.py
    │   ├── test_sensor_simulator.py
    │   └── test_warning_processor.py
    ├── docker-compose.yml
    ├── pytest.ini
    ├── requirements.txt
    ├── .env.example
    ├── .gitignore
    └── README.md

## 5. MongoDB Collections

The prototype uses several MongoDB collections to separate responsibilities.

| Collection                | Purpose                                                 |
| ------------------------- | ------------------------------------------------------- |
| `raw_measurements`        | Stores original generated input records                 |
| `validated_measurements`  | Stores records that passed validation                   |
| `failed_measurements`     | Stores invalid records with validation errors           |
| `warning_events`          | Stores warning-relevant measurements                    |
| `batch_runs`              | Stores batch execution and recovery metadata            |
| `environmental_summaries` | Stores generated summary documents for planning reports |

## 6. Environment Setup

### 6.1 Clone or open the repository

    cd ~/Documents/data-engineering-ii-municipal-sensor-platform

### 6.2 Create and activate the virtual environment

    python3 -m venv .venv
    source .venv/bin/activate

After activation, the terminal should show:

    (.venv)

### 6.3 Install dependencies

    python -m pip install --upgrade pip
    python -m pip install -r requirements.txt

### 6.4 Create local environment file

    cp .env.example .env

The .env file contains the local MongoDB connection and collection names.

Example:

    MONGODB_URI=mongodb://admin:adminpassword@localhost:27017/
    MONGODB_DATABASE=municipal_sensor_data_db

    RAW_COLLECTION=raw_measurements
    VALIDATED_COLLECTION=validated_measurements
    FAILED_COLLECTION=failed_measurements
    WARNING_COLLECTION=warning_events
    BATCH_RUN_COLLECTION=batch_runs
    SUMMARY_COLLECTION=environmental_summaries

    BATCH_SIZE=1000

The .env file is ignored by Git.

## 7. Start MongoDB

Start MongoDB with Docker Compose:

    docker compose up -d

Check the container status:

    docker compose ps

Expected result: the MongoDB container should be running.

## 8. Run the System

The following commands assume that the virtual environment is active and MongoDB is running.

### 8.1 Generate sensor data

Fixed deterministic dataset:

    python -m src.sensor_simulator --mode fixed

New timestamp batch:

    python -m src.sensor_simulator --mode new-batch

The fixed mode creates reproducible test and demo data. The new-batch mode creates a new timestamp window and therefore new measurement IDs.

### 8.2 Run the batch pipeline

Fixed mode:

    python -m src.batch_pipeline --mode fixed

New-batch mode:

    python -m src.batch_pipeline --mode new-batch

The batch pipeline:

1. generates sensor readings
2. validates records
3. separates failed records
4. creates batches
5. stores validated records in MongoDB
6. stores batch run metadata
7. tracks processed and failed records

### 8.3 Run the warning processor

Fixed mode:

    python -m src.stream_warning_processor --mode fixed

New-batch mode:

    python -m src.stream_warning_processor --mode new-batch

The warning processor identifies warning-relevant records and stores them in the warning_events collection.

### 8.4 Query environmental data

    python -m src.query_environmental_data

This script demonstrates that the stored data is accessible for downstream consumers. It queries:

 - latest readings by station
 - recent warning events
 - historical averages by location and metric
 - failed measurements
 - batch run status

### 8.5 Generate planner report

    python -m src.generate_planner_report

The generated report is written to:

    data/processed/planner_environmental_report.txt

The report file is ignored by Git because it is generated output.

### 8.6 Verify MongoDB data

    python -m src.verify_mongodb_data

This script prints document counts and example documents from the main MongoDB collections.

## 9. Failure Scenario Simulation

The project includes a controlled failure scenario:

    python -m src.simulate_failure_scenarios

This script creates six records:

 - one valid record
 - one record with missing sensor_id
 - one record with invalid numeric value
 - one record with unknown metric type
 - one record with out-of-range value
 - one record with invalid timestamp

Expected behavior:

| Input             | Expected handling                      |
| ----------------- | -------------------------------------- |
| valid record      | inserted into `validated_measurements` |
| invalid records   | inserted into `failed_measurements`    |
| validation errors | stored with each failed record         |
| batch run         | completed with failed-record count     |

This demonstrates that the system does not silently ignore invalid records. Instead, it separates failed records, stores validation errors and keeps processing valid data.

## 10. Dashboard

The project includes a Streamlit dashboard:

    streamlit run src/dashboard.py

The dashboard is available locally, usually at:

    http://localhost:8501

The dashboard visualizes:

 - collection counts
 - warning events by location
 - warning events by metric
 - latest warning events
 - historical averages for city planners
 - failed measurements and validation errors
 - batch run health

The sidebar includes filters for:

 - locations
 - metrics
 - warning levels
 - batch statuses

The dashboard is a lightweight prototype. It is not a production front-end, but it demonstrates that the stored MongoDB data is accessible and usable.

## 11. Automated Tests

Run the full test suite:

    python -m pytest -v

Current test coverage includes:

| Test file                   | Coverage                                                                                                              |
| --------------------------- | --------------------------------------------------------------------------------------------------------------------- |
| `test_sensor_simulator.py`  | deterministic generation, required fields, record count, valid statuses                                               |
| `test_data_validator.py`    | valid records, missing fields, invalid numeric values, unknown metrics, out-of-range values, failed-record separation |
| `test_batch_processor.py`   | batch splitting, empty input, invalid batch size                                                                      |
| `test_warning_processor.py` | warning levels, critical levels, unknown metrics, warning event creation and filtering                                |

Expected result:

    24 passed

## 12. Reliability and Recovery Aspects

The prototype includes several reliability mechanisms.

| Mechanism                 | Purpose                                                      |
| ------------------------- | ------------------------------------------------------------ |
| Validation before storage | prevents invalid data from entering the validated collection |
| Failed-record collection  | stores invalid data with error reasons                       |
| Unique measurement IDs    | support idempotent validated writes                          |
| Upsert logic              | prevents duplicate validated measurements and warning events |
| Batch run tracking        | stores run status, processed records and failed records      |
| MongoDB indexes           | improve queryability and support uniqueness                  |
| Verification script       | checks database state after processing                       |
| Automated tests           | verify core logic                                            |

## 13. ACID and CAP Boundary

This prototype does not claim to be a full production-grade distributed data platform.

### ACID

MongoDB supports atomicity for single-document operations. The prototype uses document-level writes, upserts, unique indexes and validation logic to keep stored data consistent. It does not implement a full multi-document transaction across all collections for the entire pipeline.

For this prototype, the relevant reliability focus is:

 - consistent validation before storage
 - unique IDs
 - idempotent upserts
 - separation of valid and failed records
 - batch run tracking

### CAP theorem

The local prototype runs with a single MongoDB Docker container. Therefore, it does not demonstrate distributed CAP trade-offs in practice.

For a future distributed setup, MongoDB deployment decisions would need to consider the balance between:

 - consistency
 - availability
 - partition tolerance

In this local prototype, reliability is demonstrated through validation, batch tracking, idempotent writes, queryability and failure handling rather than through distributed cluster behavior.

## 14. Typical Development Run Order

A typical full demonstration run is:

    source .venv/bin/activate
    docker compose up -d

    python -m src.batch_pipeline --mode fixed
    python -m src.stream_warning_processor --mode fixed
    python -m src.simulate_failure_scenarios
    python -m src.batch_pipeline --mode new-batch
    python -m src.stream_warning_processor --mode new-batch

    python -m src.verify_mongodb_data
    python -m src.query_environmental_data
    python -m src.generate_planner_report

    python -m pytest -v
    streamlit run src/dashboard.py

## 15. Notes on Generated Files

The following files are generated during execution and ignored by Git:

    data/raw/*.csv
    data/raw/*.jsonl
    data/processed/*.csv
    data/processed/*.jsonl
    data/processed/*.txt
    data/failed/*.csv
    data/failed/*.jsonl

The .env file and virtual environment are also ignored.

## 16. Current Limitations

The prototype has some deliberate limitations:

 - It runs locally and is not deployed to a cloud environment.
 - It uses a local MongoDB container rather than a distributed MongoDB cluster.
 - The dashboard is a prototype, not a production front-end.
 - The warning path simulates near-real-time processing but does not use Kafka or Spark Streaming.
 - The sensor data is synthetic.
 - The prototype does not implement a full multi-document transaction across all collections.
 - CAP trade-offs are discussed conceptually but not demonstrated with a distributed cluster.

## 17. Project Status

Implemented:

 - municipal sensor simulator
 - fixed and new-batch data generation modes
 - data validation
 - failed-record handling
 - batch processing
 - batch run tracking
 - MongoDB storage with indexes
 - warning event processor
 - query scripts
 - planner report generation
 - failure scenario simulation
 - MongoDB verification script
 - Streamlit dashboard
 - automated tests

This provides a complete local prototype for the revised Task 1.1.1 concept.