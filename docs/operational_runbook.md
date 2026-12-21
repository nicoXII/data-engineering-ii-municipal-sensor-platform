# Operational Runbook  
# Municipal Environmental Sensor Data Platform

## 1. Purpose of this Runbook

This operational runbook describes how the municipal environmental sensor data prototype is operated, checked and recovered in case of failures.

The prototype supports two main use cases:

1. **Near-real-time warning support** for warning-relevant sensor measurements.
2. **Batch-based historical storage and reporting** for city planners.

The system uses MongoDB collections to separate raw measurements, validated measurements, failed measurements, warning events, batch runs and environmental summaries. The README defines these collections and their responsibilities, including `validated_measurements`, `failed_measurements`, `warning_events`, `batch_runs` and `environmental_summaries`. 

This runbook focuses on operating the local prototype in a reproducible way.

---

## 2. Responsible Role

The responsible role is the **Municipal Data Operations Engineer**.

This role is responsible for:

- starting and checking the MongoDB container
- running the batch pipeline
- running the warning processor
- checking failed records
- checking batch run status
- generating planner reports
- reviewing the dashboard
- escalating technical or data quality issues

In a production environment, this role would likely be part of a municipal IT or data operations team.

---

## 3. Required System State Before Operation

Before running the system, the following conditions must be met:

| Requirement               | Check                                                 |
|---------------------------|-------------------------------------------------------|
| Project folder available  | Repository exists locally                             |
| Python environment active | Terminal shows `(.venv)`                              |
| Dependencies installed    | `python -m pip install -r requirements.txt` completed |
| `.env` file exists        | Created from `.env.example`                           |
| Docker Desktop running    | Docker is active                                      |
| MongoDB container running | `docker compose ps` shows container status            |
| MongoDB reachable         | `python -m src.verify_mongodb_data` runs successfully |

The README describes the standard setup with virtual environment activation, dependency installation, `.env` creation and Docker Compose startup. 

---

## 4. Standard Startup Procedure

### 4.1 Open the project folder

    cd ~/Documents/data-engineering-ii-municipal-sensor-platform

### 4.2 Activate the Python environment

    source .venv/bin/activate

Expected terminal prefix:

    (.venv)

### 4.3 Start MongoDB

    docker compose up -d

### 4.4 Check MongoDB container status

    docker compose ps

Expected result:

    de2_municipal_mongodb   Up

### 4.5 Verify MongoDB access

    python -m src.verify_mongodb_data

Expected result:

    MongoDB verification completed successfully.

---

## 5. Standard Batch Routine

Keep earlier prototype data separate. For a first trial, use `export MONGODB_DATABASE=municipal_sensor_phase2` in the same terminal for every command below. Use a fresh name if that database already exists. This leaves your normal `.env` unchanged.

    python -m src.batch_pipeline --mode fixed
    python -m src.verify_warning_consistency --mode fixed

The 23 August 2026 sample has 1,152 readings and 389 warning events. Check for zero missing, unexpected, mismatched, duplicate and invalid entries. A successful consistency check alone cannot establish that every time slot arrived.

    python -m src.batch_pipeline --mode new-batch
    python -m src.verify_warning_consistency --mode new-batch

The default day is yesterday in UTC. Record the printed UTC day. To retry later, append `--date YYYY-MM-DD` to both new-batch commands using that date. A second run on the same UTC day is a replay.

### 5.1 City simulation

Keep the larger sample separate from the original demo. Use a fresh database for the first run. For 23 August 2026, expect 8,064 readings, zero rejected rows and 691 warning events (587 warning and 104 critical). At batch size 1,000, each day has eight full batches and one batch of 64.

    export MONGODB_DATABASE=municipal_city84_demo
    python -m src.batch_pipeline --stations 28
    python -m src.verify_warning_consistency

For the 62-day sample, check available disk space first. Allow room for raw and validated copies, indexes, logs and warnings. Choose a separate database and keep the same terminal open for verification.

    export MONGODB_DATABASE=municipal_city84_summer
    python -m src.batch_pipeline --stations 28 --mode new-batch --date 2026-07-01 --days 62
    python -m src.verify_mongodb_data

A clean run should contain 499,968 raw and 499,968 validated readings, 49,935 warning events, zero rejected rows and 62 completed daily runs. For a read-only consistency check across all days, run the following from the project root.

```bash
python - <<'PYTHON'
from datetime import date, timedelta
from src.mongodb_client import MongoDBClient
from src.verify_warning_consistency import verify_day

client = MongoDBClient()
try:
    for offset in range(62):
        day = date(2026, 7, 1) + timedelta(days=offset)
        result = verify_day(client, day)
        defects = ("missing", "unexpected", "mismatched", "duplicates", "invalid")
        if result["readings"] != 8064 or any(result[k] for k in defects):
            raise SystemExit(f"{day} failed: {result}")
    print("All 62 days passed.")
finally:
    client.close()
PYTHON
```

The importer stops on an error. Inspect the last printed UTC date and run ID. After resolving the cause, repeat the failed day and the remaining dates with the original station count. For example, if 30 August failed, use `python -m src.batch_pipeline --stations 28 --mode new-batch --date 2026-08-30 --days 2`. A retry adds run logs. Existing valid readings and warnings keep their IDs. There is no automatic checkpoint resume. Restore the original database setting after the experiment.

## 6. Warning recovery

The pipeline derives warnings from MongoDB after each validated batch. If a write to the warning collection fails, inspect the run log. For a completed input day, replay and verify it, for example

    python -m src.stream_warning_processor --mode new-batch --date 2026-08-24
    python -m src.verify_warning_consistency --mode new-batch --date 2026-08-24

A clean replay should report zero changes. The replay command cannot restore missing measurements. If ingestion failed, resolve the fault and repeat the original batch command for the same date. A duplicate-key error on a conflicting value requires investigation before retry. Never clear a database to fix a discrepancy. Keep old data isolated. Report unresolved warnings to the data operations engineer.

---

## 7. Planner Report Routine

The planner report summarizes historical sensor data for city planning purposes.

### 7.1 Generate planner report

    python -m src.generate_planner_report

### 7.2 Expected output

    Planner report generated successfully.
    Report file: data/processed/planner_environmental_report.txt
    Inserted environmental summaries: 1

The report is generated into:

    data/processed/planner_environmental_report.txt

This file is generated output and ignored by Git.

### 7.3 Hourly temperature and coverage

After the daily import finishes, the municipal data engineer runs the coverage
check before publishing planner data. The command reads the configured
validated collection. Python groups temperatures one UTC day at a time.
The station registry supplies expected sites even when a sensor is silent.
Use the same station count and database as the import. Run against a stable
dataset because separate daily reads do not share a snapshot.

For the existing 62-day benchmark, run from the project root.

    MONGODB_DATABASE=municipal_city84_summer python -m src.hourly_temperature --mode new-batch --date 2026-07-01 --days 62 --stations 28

For the previous complete UTC day in a 28-station operational database, use
`python -m src.hourly_temperature --stations 28 --mode new-batch`.
For the original four-station demo in its own database, use
`python -m src.hourly_temperature --mode fixed`.

The summer command should read 166,656 temperatures and produce 41,664 complete
station-hours with no gaps. The timer includes MongoDB reads, validation,
aggregation and both CSV exports. It excludes the connection check.

The reports are stored under `data/processed/`. Repeating a time window with
the same station count replaces its reports, even across databases. Archive
any evidence you need before repeating the command. A failed read leaves
previous exports in place. Check the exit status before publishing.

| File | Purpose |
| --- | --- |
| `hourly_temperature_28stations_2026-07-01_62d.csv` | One row per station and UTC hour, including failed hours. |
| `hourly_profile_28stations_2026-07-01_62d.csv` | One row per station and hour of day, with the matched mean and number of included and excluded days. |

An hour starting at 13:00 UTC covers 13:00, 13:15, 13:30 and 13:45. A value
at 14:00 belongs to the next hour. A valid high temperature still counts.
The hour requires four distinct slots, the registered temperature sensor and
location, a valid quality flag, the expected unit and a plausible value.
The input timestamp contract is the simulator's ISO 8601 UTC format.

- `complete` indicates that a station-hour qualifies for a mean in degrees Celsius.
  A blank `mean_c` indicates insufficient quality. No values are imputed.
- `missing_minutes` lists slots lacking a valid value. `duplicate_minutes`
  lists repeated timestamps. Read both as text. `off_grid` counts unexpected
  times and `invalid` counts rejected on-grid records. A duplicate invalidates
  the hour even if all four slots are present.
- `comparable` requires all selected stations to be complete in the same UTC hour.
  If one station misses 13:15, other stations retain their individual 13:00
  means. All stations omit that date from the 13:00 profile. Other hours
  remain eligible. The profile mean is blank when no matching days remain.
  Check `comparable_days` before using a profile. Missing days can bias comparisons.

A non-zero exit with a completeness warning leaves the two diagnostic CSVs
available. Filter the detail file for `complete=False`. Check the station,
sensor, source timestamps and batch history. Escalate a silent sensor to the
field team. After correcting an import fault, replay the affected day with
the same configuration and regenerate the report. Investigate conflicting
IDs or duplicates before replay. Do not treat an incomplete hour as zero.

To exercise the silent-station case safely, use the isolated MongoDB test.
It omits one site on day one, checks day two, restores the missing inputs
and verifies that a repeat export is identical.

    TEST_MONGODB_URI="$(python -c 'from src.config import MONGODB_URI; print(MONGODB_URI or "")')" python -m pytest -q tests/test_mongodb_source.py -k hourly

### 7.4 Read-only outage exercise

Run on a stable, complete summer benchmark. Use the actual database suffix
if applicable. The script only reads validated temperatures. It writes the
three pairs of CSVs to temporary directories and retains a short text report.

    MONGODB_DATABASE=municipal_city84_summer python -m src.simulate_sensor_outage

An expected completeness failure in the middle step must be followed by a
successful replay. The final process exits successfully only if all three
stages meet the expected counts and both replay files match the baseline.
Save the terminal output and `data/processed/sensor_outage_CITY-07_2026-07-20_13UTC.txt`
after a successful run. A failed run may leave an older report on disk.

If the baseline fails, check the selected database and review section 7.3.
If the replay differs, check for concurrent writes or changed inputs. For a
real sensor outage, verify whether delayed readings exist upstream. Retain
the gap if values cannot be retrieved. Escalate missing feeds to the field
team and inform the planner of any excluded hours.

## 8. Query and Verification Routine

### 8.1 Query accessible data

    python -m src.query_environmental_data

This checks that the stored data can be used by downstream consumers.

The query script covers:

 - latest readings by station
 - recent warning events
 - historical averages by location and metric
 - failed measurements
 - batch run status

### 8.2 Verify MongoDB collections

    python -m src.verify_mongodb_data

This prints collection counts and example documents from the main collections.

Important collections to check:

| Collection                | Expected purpose                       |
| ------------------------- | -------------------------------------- |
| `raw_measurements`        | original generated records             |
| `validated_measurements`  | valid records                          |
| `failed_measurements`     | invalid records with validation errors |
| `warning_events`          | warning-relevant records               |
| `batch_runs`              | batch execution metadata               |
| `environmental_summaries` | planner report summaries               |

---

## 9. Dashboard Monitoring

Start the dashboard with:

    streamlit run src/dashboard.py

The dashboard usually opens at:

    http://localhost:8501

The dashboard should be used to monitor:

| Dashboard area          | Operational meaning                          |
| ----------------------- | -------------------------------------------- |
| Validated measurements  | volume of usable stored data                 |
| Warning events          | number of warning-relevant records           |
| Failed measurements     | data quality problems                        |
| Batch runs              | operational execution history                |
| Environmental summaries | generated reporting outputs                  |
| Warning charts          | warning concentration by location and metric |
| Failed-record table     | validation errors requiring review           |
| Batch run table         | status, processed records and failed records |

The dashboard is described in the README as a lightweight prototype that demonstrates data accessibility and usability, not as a production front-end.

---

## 10. Failure Handling

### 10.1 MongoDB unavailable

#### Symptoms

 - pipeline does not start
 - connection error
 - verification script fails
 - dashboard cannot load data

#### Check

    docker compose ps

#### Recovery

    docker compose up -d
    python -m src.verify_mongodb_data

#### Escalation

Escalate if MongoDB does not restart or data cannot be queried after restart.

### 10.2 Invalid sensor records

#### Symptoms

 - failed_measurements count increases
 - dashboard shows failed measurements
 - query script returns failed records
 - failure scenario shows validation errors

#### Check

    python -m src.query_environmental_data

or open the dashboard and review:

    Failed Measurements and Data Quality Issues

#### Expected handling

Invalid records are not inserted into validated_measurements. They are written to failed_measurements with validation errors.

Possible validation errors include:

 - missing required field
 - invalid numeric value
 - unknown metric type
 - out-of-range value
 - invalid timestamp

The README describes the controlled failure scenario that creates invalid records and stores them in failed_measurements with validation errors.

### 10.3 Duplicate records

#### Symptoms

 - same fixed dataset is processed again
 - validated measurement count does not increase
 - warning event count does not increase

#### Explanation

This is expected behavior for fixed mode. The system uses unique measurement IDs and upsert logic. Duplicate validated measurements and warning events are not inserted again.

#### Check

Run fixed mode twice:

    python -m src.batch_pipeline --mode fixed
    python -m src.batch_pipeline --mode fixed
    python -m src.verify_mongodb_data

Expected behavior:

 - validated_measurements remains stable
 - warning_events remains stable after repeated fixed warning processing
 - batch_runs increases because each execution is a separate operational run

The README explicitly lists unique measurement IDs and upsert logic as reliability mechanisms.

### 10.4 Batch run failed

#### Symptoms

 - batch run status is failed
 - error message appears in batch_runs
 - pipeline output shows an exception

#### Check

    python -m src.query_environmental_data

or check dashboard section:

    Batch Run Health

#### Recovery

1. Review the error message in batch_runs.
2. Check whether MongoDB is running.
3. Check whether environment variables are correct.
4. Restart MongoDB if needed.
5. Re-run the failed pipeline command for the same UTC day.

#### Escalation

Escalate if repeated batch failures occur or if the same data quality error affects many records.

### 10.5 High warning volume

#### Symptoms

 - dashboard shows unusually high warning events
 - one location dominates warning counts
 - one metric dominates warning counts

#### Check

Use the dashboard filters:

 - location
 - metric
 - warning level

#### Action

1. Review affected location.
2. Review affected metric.
3. Check if sensor values are plausible.
4. Check if the sensor may be faulty.
5. Escalate to environmental department if warning values appear plausible.

---

## 11. Controlled Failure Scenario

Run:

    MONGODB_DATABASE=municipal_failure_demo python -m src.simulate_failure_scenarios

Expected result:

    Input records: 6
    Valid records: 1
    Failed records: 5
    Inserted failed records: 5
    Processed valid batch 1/1
    Failure scenario completed successfully.

This scenario proves that:

| Case                   | Expected handling                  |
| ---------------------- | ---------------------------------- |
| valid record           | stored in `validated_measurements` |
| missing required field | stored in `failed_measurements`    |
| invalid numeric value  | stored in `failed_measurements`    |
| unknown metric type    | stored in `failed_measurements`    |
| out-of-range value     | stored in `failed_measurements`    |
| invalid timestamp      | stored in `failed_measurements`    |

This scenario should be used for evidence screenshots and operational validation.

---

## 12. Automated Test Routine

Run:

    python -m pytest -v

Expected result:

    63 passed, 7 skipped

See README section 11 to include the seven optional database tests. With these enabled, expect 70 passing tests.

The test suite covers:

 - sensor simulator
 - data validator
 - batch processor
 - warning processor

The README documents the current test coverage and expected result.

---

## 13. Standard Demonstration Sequence

Use this sequence for a complete local demonstration:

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

This is the same general demonstration sequence documented in the README.

---

## 14. Operational Monitoring Checklist

Before each run:

 - Python virtual environment is active.
 - Docker Desktop is running.
 - MongoDB container is running.
 - .env file exists.
 - Latest code is committed or intentionally uncommitted.

After each batch run:

 - Batch pipeline completed successfully.
 - batch_runs contains the latest execution.
 - records_processed matches expected valid records.
 - records_failed is reviewed.
 - Failed records are checked if count is greater than zero.
 - Dashboard loads successfully.
 - Query script runs successfully.

Before documentation screenshots:

 - Run fixed batch.
 - Run new-batch batch.
 - Run warning processor.
 - Run failure scenario.
 - Run verification script.
 - Run query script.
 - Run tests.
 - Open dashboard.

---

## 15. Escalation Rules

Escalate to the responsible tutor or technical reviewer if:

 - MongoDB cannot be started.
 - the pipeline repeatedly fails without a clear cause.
 - validation errors affect a large part of the dataset.
 - warning values appear unrealistic but are not rejected by validation.
 - dashboard and query scripts show inconsistent counts.
 - tests fail after changes.
 - GitHub repository state cannot be reproduced locally.

---

## 16. Current Prototype Limitations

The runbook applies to the local prototype only.

Known limitations:

 - warnings after batch writes, no continuous stream
 - no production scheduler
 - no cloud deployment
 - no distributed MongoDB cluster
 - no Kafka or Spark Streaming
 - no full multi-document transaction across all collections
 - no production alerting system
 - synthetic sensor data only

The README also states that the prototype does not claim to be a production-grade distributed data platform and does not demonstrate CAP trade-offs in practice.