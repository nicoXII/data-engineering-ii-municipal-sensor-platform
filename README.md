# Municipal Environmental Sensor Data Platform

This repository contains a revised Data Engineering II prototype for Task 1.1: choosing a suitable database and storing sensor data in batches.

The project implements a municipal environmental sensor data platform with batch-based MongoDB storage, warning checks after each stored batch, data quality checks, recovery tracking, query access, reporting, automated tests and a small dashboard.

## 1. Project Purpose

The prototype is based on a municipal environmental monitoring scenario. A municipality collects environmental measurements from sensors distributed across different city locations. The data is intended to support two main use cases:

1. **Warning support**
   Warning-relevant sensor measurements are identified and written to a dedicated MongoDB collection. This output can later be used by a citizen-facing warning application.

2. **Batch-based historical storage and reporting**  
   Validated sensor measurements are stored in MongoDB in configurable batches. The stored data can be queried and summarized for long-term environmental reporting by city planners.

The system is not intended to be a full production platform. It is a local, reproducible prototype that demonstrates core data engineering concepts: ingestion, validation, batch processing, database storage, warning detection, failure handling, queryability, reporting, testing and dashboard-based access.

## 2. Architecture Overview

The simulator generates each UTC day in the batch pipeline. The loader separates rejected readings, stores valid ones, then reads each confirmed batch back by measurement ID. Both reporting and warning detection use `validated_measurements`. A separate replay command can reconstruct missing warnings without running the simulator.

```mermaid
flowchart TD
    S[Sensor simulator] --> R[Raw records]
    S --> V[Validation]
    V -->|Reject| F[Failed measurements]
    V -->|Accept| B[Batch write]
    B --> M[(Validated measurements)]
    M --> W[Check thresholds]
    W --> E[(Warning events)]
    M --> P[Planner report]
    E --> D[Dashboard]
    M --> D
```

This prototype checks values after a batch is stored. A nightly import alone would delay warnings until that import. A future live feeder could submit smaller batches as readings arrive. The demonstration thresholds are illustrative.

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
    │   ├── operational_runbook.md
    │   └── ...
    ├── src/
    │   ├── __init__.py
    │   ├── batch_pipeline.py
    │   ├── batch_processor.py
    │   ├── batch_recovery.py
    │   ├── batch_run_tracker.py
    │   ├── city_scenario.py
    │   ├── config.py
    │   ├── dashboard.py
    │   ├── data_validator.py
    │   ├── generate_planner_report.py
    │   ├── hourly_temperature.py
    │   ├── measurement_window.py
    │   ├── metric_rules.py
    │   ├── mongodb_client.py
    │   ├── query_environmental_data.py
    │   ├── sensor_simulator.py
    │   ├── simulate_batch_recovery.py
    │   ├── simulate_failure_scenarios.py
    │   ├── simulate_operational_failures.py
    │   ├── simulate_sensor_outage.py
    │   ├── storage_guard.py
    │   ├── stream_warning_processor.py
    │   ├── verify_mongodb_data.py
    │   └── verify_warning_consistency.py
    ├── tests/
    │   ├── test_batch_processor.py
    │   ├── test_batch_recovery.py
    │   ├── test_city_scenario.py
    │   ├── test_data_validator.py
    │   ├── test_hourly_temperature.py
    │   ├── test_mongodb_source.py
    │   ├── test_sensor_outage.py
    │   ├── test_shared_source.py
    │   ├── test_sensor_simulator.py
    │   ├── test_storage_guard.py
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

## Run the automatic sample import from a fresh clone

Start Docker Desktop or Docker Engine with Compose v2. From the repository root run

    docker compose -p iu-p2-demo -f compose.demo.yaml up --build --exit-code-from loader

Compose starts a separate MongoDB 7 service. After its health check passes,
the Dockerfile's Python entry point creates the indexes, imports 23 August 2026
UTC for 28 stations and verifies the stored readings and warning events.
Allow at least 2 GiB free on the MongoDB filesystem. A first build needs
access to pull images and packages. No local Python, .env file or CSV is needed.

Expect 8,064 validated readings, 691 warnings, zero rejects and
`Automatic sample import and warning verification: PASS`. Check for exit code 0.
The command stops the demo services when the loader exits. The separate named
volume persists. Running the command again keeps the same readings and warnings
and adds a run log for a completed replay. An interrupted run resumes from the
last checkpoint after the worker lease expires. Inspect previous output with

    docker compose -p iu-p2-demo -f compose.demo.yaml logs loader

This isolated demo has no published ports and no database authentication.
Use it only on a trusted local machine for synthetic data. The development
setup below runs separately and includes the dashboard and test tools.

## 6. Environment Setup

Use Python 3.11 or newer. Keep your existing local `.env` when applying the update.

**First use after the September prototype.** Use a separate database in your terminal, for example `export MONGODB_DATABASE=municipal_sensor_phase2`. This overrides the local file for the current shell. Use the same setting when launching the dashboard. Earlier runs may contain duplicate raw rows, stale warnings and reused IDs. The update does not delete or migrate them.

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

    cp -n .env.example .env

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
    MONGODB_MIN_FREE_MIB=2048

The .env file is ignored by Git.

## 7. Start MongoDB

Start MongoDB with Docker Compose:

    docker compose up -d

Check the container status:

    docker compose ps

Expected result: the MongoDB container should be running.

## 8. Run the System

The following commands assume that the virtual environment is active and MongoDB is running.

### 8.1 Choose a UTC day

The simulator command is an optional CSV preview. It overwrites the local preview file. The database loader does not read that file.

    python -m src.sensor_simulator --mode fixed

The default demo has four stations and twelve sensors. Fixed mode represents 23 August 2026. New-batch mode defaults to yesterday in UTC. The simulator uses a repeatable seed per date. A retry of the same day reuses the same 1,152 measurement IDs and values. Use an explicit completed date for additional days or retries across midnight.

### 8.2 Load and verify

    python -m src.batch_pipeline --mode fixed
    python -m src.verify_warning_consistency --mode fixed

Expect 1,152 validated readings and 389 warnings on the fixed day. An interrupted run keeps its ID across attempts. Repeating a completed day starts a new run. The raw simulator records use the measurement ID as the MongoDB document ID. A conflicting value or unit for an existing validated ID causes a write error. Investigate the source before retrying.

    python -m src.batch_pipeline --mode new-batch --date 2026-08-24
    python -m src.verify_warning_consistency --mode new-batch --date 2026-08-24

The read-only check compares stored warnings with validated measurements, including station, value, unit, time and level. It exits unsuccessfully for missing inputs or inconsistencies. Check the reading count separately for completeness.

### 8.3 Replay warnings if necessary

    python -m src.stream_warning_processor --mode new-batch --date 2026-08-24

Replay reads the selected day from MongoDB. It creates missing events and corrects changed event fields, preserving the original creation time. A clean replay writes zero changes. Unexpected old alerts are reported by the verification command and require investigation. Replay never deletes them.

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

### 8.7 Simulate a larger city

The original four-station demo remains available without arguments. Select 5 to 28 stations for a separate synthetic network with stable IDs from `CITY-01` to `CITY-28`. The two networks have distinct IDs. Use a separate database for each experiment because reports and warning checks read all matching stations.

    python -m src.sensor_simulator --stations 28
    export MONGODB_DATABASE=municipal_city84_demo
    python -m src.batch_pipeline --stations 28
    python -m src.verify_warning_consistency

The CSV preview needs no database. The batch pipeline uses the same deterministic generator directly. The verification and warning replay commands read one stored UTC day and require no station argument. Use the same database setting when starting the dashboard.

At full size there are seven sites of each neighbourhood type. Each site measures temperature and humidity, plus noise in the city centre, PM2.5 in parks, smoke in industrial areas or CO2 in residential districts. Simulated temperatures combine annual and daily cycles, a nine-day fluctuation, a neighbourhood offset and random variation. These assumptions allow hourly comparisons. They cannot establish real temperature differences between neighbourhoods.

| Scenario | Sensors | Readings per complete UTC day | Days | Total readings |
| --- | ---: | ---: | ---: | ---: |
| Original demo | 12 | 1,152 | 1 | 1,152 |
| City | 84 | 8,064 | 1 | 8,064 |
| City, 1 July to 31 August 2026 inclusive | 84 | 8,064 | 62 | 499,968 |

Each sensor produces four readings per hour, from 00:00 through 23:45 UTC. To generate the summer sample, choose either the CSV preview or the database import. Use a fresh database name for a new measurement of import performance.

    python -m src.sensor_simulator --stations 28 --mode new-batch --date 2026-07-01 --days 62
    MONGODB_DATABASE=municipal_city84_summer python -m src.batch_pipeline --stations 28 --mode new-batch --date 2026-07-01 --days 62

The date selects the first day. Without a date, new-batch mode takes the last requested number of complete UTC days. Both commands process the period one day at a time. Every imported day has its own run ID. A retry of the same dates reuses the same measurement IDs and values.

With 84 sensors at constant sampling frequency, one, two and three 365-day years yield 2,943,360, 5,886,720 and 8,830,080 readings respectively. Add 8,064 per leap day. These projections assume full coverage and a fixed network. The summer sample exercises about 17% of one year's volume and excludes winter conditions. Storage estimates must also include raw copies, warnings, indexes and logs.

### 8.8 Compare hourly temperatures across sites

Use the stored summer sample after a successful 62-day import. Substitute your
database name if you used a benchmark suffix. The command reads validated
temperatures and writes two CSV reports. It does not import data or update MongoDB.

    MONGODB_DATABASE=municipal_city84_summer python -m src.hourly_temperature --mode new-batch --date 2026-07-01 --days 62 --stations 28

Each station needs exactly one valid temperature at minutes 00, 15, 30 and 45
of each UTC hour. Missing, duplicate, off-grid or invalid readings leave the
hourly mean blank. A complete summer run produces 41,664 station-hours from
166,656 temperature readings. The report also builds 672 profiles, one for
each station and hour of the day. A profile compares only dates when every
selected station has a complete reading set for that hour.

See [the hourly reporting procedure](docs/operational_runbook.md#73-hourly-temperature-and-coverage)
for the CSV fields, failure handling and a test with a silent station.

### 8.9 Simulate the loss of one temperature sensor

    MONGODB_DATABASE=municipal_city84_summer python -m src.simulate_sensor_outage

The read-only experiment withholds four observations during the hottest
station-hour in the summer sample. It verifies how the planner report handles
missing data and checks both replay files against the baseline. See the
[hourly analysis and outage results](docs/hourly_results.md).

## 9. Failure Scenario Simulation

The project includes a controlled failure scenario:

    MONGODB_DATABASE=municipal_failure_demo python -m src.simulate_failure_scenarios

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
| `test_shared_source.py` | date selection, consistency checks and rejected values |
| `test_city_scenario.py` | station coverage, quarter-hour slots, seasonal variation, reproducible CSV and date boundaries |
| `test_hourly_temperature.py` | hourly means, missing and duplicate slots, quality checks, comparison rules and interrupted exports |
| `test_sensor_outage.py` | sensor isolation, report replay and incomplete baseline handling |
| `test_batch_recovery.py` | input identity and checkpoint boundaries |
| `test_storage_guard.py` | capacity boundaries, invalid readings, missing permissions and local drill restrictions |
| `test_mongodb_source.py` | connection and capacity recovery, persistence, replay, conflicting IDs, interrupted daily and multi-day imports, worker ownership and hourly gap recovery |

The default run passes 82 tests and skips 20 MongoDB integration tests. The full suite contains 102 tests. To include them, set `TEST_MONGODB_URI` to a local standalone server with permission to read `dbStats` on `local` and to create and drop temporary databases. Each test uses a new UUID-based database and drops only that test database during cleanup. With a local test instance configured in `.env`, run

    TEST_MONGODB_URI="$(python -c 'from src.config import MONGODB_URI; print(MONGODB_URI or "")')" python -m pytest -q

## 12. Reliability and Recovery Aspects

The daily loader stores a checkpoint in `batch_runs` after the validated batch
and its warning writes have succeeded. On restart it checks the input and
confirmed records, then resumes at the first unconfirmed batch. If a day
already completed, a new run replays the day using stable measurement IDs.

### 12.1 Run the recovery demonstration

    python -m src.simulate_batch_recovery

The demonstration uses a new local database with a random name. It simulates
a process crash after the fourth validated write and before warning processing.
The parent starts a fresh Python process without telling it the batch number.
Expect a restart at batch 4, a total of 8,064 validated readings and 691 warnings.
The script saves `data/processed/batch_recovery.txt` and prints the database
name for inspection. Keep this database separate from the benchmark.
See [the recovery procedure](docs/operational_runbook.md#104-batch-run-failed)
for ordinary restarts, storage failures and limits.

### 12.2 Connection loss and storage checks

    python -m src.storage_guard
    python -m src.simulate_operational_failures

The first command checks the MongoDB filesystem. The loader repeats the check
before creating indexes, staging input and processing each batch. The default
minimum is 2 GiB. See [the operating procedure](docs/operational_runbook.md#connection-and-storage-drills)
for permissions, thresholds and recovery steps.

The second command uses two new local databases. It disconnects one worker
before confirmation of batch 4, then tests a separate import with an artificially
raised storage limit. Both runs must resume at batch 4 and finish with 8,064
validated readings and 691 consistent warnings. The drill writes
`data/processed/operational_failures.txt` after both scenarios pass.
The MongoDB service stays online. No disk is filled. During the drill,
`Could not record failure` and `MongoDB storage low` are intentional on
the first attempts. Confirm both final PASS messages.

### 12.3 Reliability mechanisms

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
    python -m src.verify_warning_consistency --mode fixed
    python -m src.batch_pipeline --mode new-batch --date 2026-08-24
    python -m src.verify_warning_consistency --mode new-batch --date 2026-08-24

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
 - Warning detection runs after each stored batch. It is not a continuous stream.
 - The loader regenerates one UTC day in memory and checks the confirmed prefix on restart. A scheduler or operator must restart a terminated process.
 - The checkpoint covers one deterministic source day. A fresh replay of a completed day can create new rejection logs.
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
 - automatic checkpoint selection on restart
 - MongoDB storage with indexes
 - warning event processor
 - query scripts
 - planner report generation
 - failure scenario simulation
 - MongoDB verification script
 - Streamlit dashboard
 - automated tests

Automatic process scheduling and deployment remain separate development tasks.

## 18. Technical Evidence

The following screenshots document the implementation,
reproducibility, performance and reliability of the municipal
environmental sensor data platform.

| Evidence | Description |
|---|---|
| [Fresh Clone Verification](docs/evidence/screenshots/01_fresh_clone_verification.png) | Automated sample data ingestion in an isolated Docker Compose environment. |
| [Performance Benchmark](docs/evidence/screenshots/02_performance_benchmark.png) | Import of 499,968 sensor measurements, including throughput, query latency and storage consumption. |
| [Hourly Aggregation](docs/evidence/screenshots/03_hourly_aggregation.png) | Hourly temperature aggregation and completeness verification across 28 stations. |
| [Sensor Outage](docs/evidence/screenshots/04_sensor_outage.png) | Detection of missing measurements and their impact on historical comparisons. |
| [Batch Recovery](docs/evidence/screenshots/05_batch_recovery.png) | Checkpoint-based recovery following a controlled process interruption. |
| [Operational Failures](docs/evidence/screenshots/06_operational_failures.png) | Recovery following a connection interruption and a simulated storage capacity shortage. |
| [Automated Tests](docs/evidence/screenshots/07_automated_tests.png) | Successful execution of 102 automated tests, including MongoDB integration tests. |
| [Dashboard](docs/evidence/screenshots/08_dashboard.png) | Visualization of stored measurements, warning events and operational indicators. |
