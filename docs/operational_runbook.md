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

The default day is yesterday in UTC. Record the printed UTC day. To retry later, append `--date YYYY-MM-DD` to both new-batch commands using that date. Retrying a completed day starts a replay. Retrying an unfinished day resumes its checkpoint.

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

The importer stops on an error. Inspect the last printed UTC date and run ID. After resolving the cause, repeat the failed day and the remaining dates with the original station count. For example, if 30 August failed, use `python -m src.batch_pipeline --stations 28 --mode new-batch --date 2026-08-30 --days 2`. The daily loader automatically resumes the interrupted run. It preserves the IDs of existing readings and warnings. Section 10.4 describes the restart conditions. Restore the original database setting after the experiment.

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
 - batch_runs increases when a completed day is replayed. A retry of an interrupted run increments its attempt counter instead.

The README explicitly lists unique measurement IDs and upsert logic as reliability mechanisms.

### 10.4 Batch run failed

The municipal data engineer checks the printed UTC day, database, run ID and
last confirmed batch. A caught error normally leaves status `failed`. A process
crash or a failed error write can leave `running`. The loader persists the
exception type. Consult the terminal log for details.

#### Restart procedure

1. Stop overlapping jobs. If storage is full, pause imports, check capacity on the
   MongoDB volume and Docker host, then reclaim approved space or expand the
   volume. Do not remove database files or clear collections. For a connection
   failure, restore connectivity and check `docker compose ps`.
2. Check the original database, collection names, UTC date, station count, batch
   size and generator version. Use the original explicit date across midnight.
3. Restart a failed run after correcting the cause. After a hard stop, wait for
   the 60-second lease to expire. Confirm the old worker is no longer active.
   The loader checks ownership and rejects a competing claim while the lease
   is active. The attempt counter prevents an old worker from changing the
   new owner's checkpoint. Run one loader per database at a time.
4. For example, in the original 28-station database, run the following for an
   interrupted day with the default batch size.

       BATCH_SIZE=1000 python -m src.batch_pipeline --stations 28 --mode new-batch --date 2026-08-23
       python -m src.verify_warning_consistency --mode new-batch --date 2026-08-23
       python -m src.hourly_temperature --stations 28 --mode new-batch --date 2026-08-23

5. Verify the same run ID, the incremented attempt, the first unconfirmed batch,
   the expected total of 8,064 valid readings for a clean day, the warning
   consistency result and 672 complete temperature station-hours. Investigate
   discrepancies before releasing reports. Check any quarantined records.

Repeating the exact multi-day window resumes at its unfinished day if the
checkpoint exists. Alternatively run the failed day through the last requested
day. A failure before the first checkpoint was created requires a fresh start
for that day. A completed day intentionally starts a new run on replay.
Older logs without a recovery key remain history and are not resume points.

#### Checkpoint semantics

The importer regenerates the source day. It checks an ordered input fingerprint,
the validation outcome, warning thresholds, destination collections and batch
size. It checks previously confirmed measurements and warnings without rewriting
them. Changed inputs, incompatible settings or inconsistent confirmed data stop
the retry. Restore the original configuration and investigate the source before
trying again. For a confirmed warning discrepancy, see section 6.

The run stores the last confirmed batch number, last measurement ID and totals
in one journalled document update. Raw and rejected rows are staged before
processing batches. Their stable keys permit retries during staging. A batch
may already have written some or all of its measurements before interruption.
The loader retries it using upserts and recomputes the associated warnings.
Zero newly written measurements can therefore be a successful retry.

This provides at-least-once batch execution with idempotent writes. No transaction
covers all collections. The prototype assumes a stable source and one local worker.
A process supervisor or operator must start the next process. An interrupted
benchmark must use a fresh database suffix for a new performance measurement.

#### Demonstration

Run `python -m src.simulate_batch_recovery` on a local MongoDB server.
The child uses a three-second lease only for the drill. It exits without cleanup
after writing batch 4. The parent verifies 3,000 confirmed and 4,000 stored
readings, waits for expiry and launches the normal loader. The script expects
batches 4 through 9, one completed run, two attempts, 8,064 raw and validated
readings each, 691 warnings and no rejections. It checks the warning content
and reports success only after all checks pass.

Each demonstration retains a new `municipal_recovery_*` database. Record the
printed name. Archive the latest successful `data/processed/batch_recovery.txt`
before a new demonstration. A failed attempt can leave an older report on disk.
This exercise tests a loader process crash. It does not simulate physical disk
exhaustion or a MongoDB server failure.

#### Connection and storage drills

The municipal data engineer runs these checks locally after changes to recovery
logic or storage configuration. Use the existing standalone Compose service.

    python -m src.storage_guard
    python -m src.simulate_operational_failures

The first command reads `fsTotalSize - fsUsedSize` (bytes) via `dbStats` on
`local`. An empty target database can return zero for both fields. The check
assumes a standalone instance with a single filesystem for the MongoDB data.
It needs permission to run that command. If the statistics are unavailable,
invalid or access is denied, stop and investigate before importing.

The daily importer checks capacity before index creation, before staging the
day and before each validated batch. The optional positive integer
`MONGODB_MIN_FREE_MIB` defaults to 2,048 MiB. The benchmark always requires
at least that amount at startup. This operating margin exceeds the measured
137.81 MiB allocated to the 62-day sample. Review the margin when the load,
indexes or retention policy change. It cannot reserve space for concurrent
writers, journal growth or the entire import. Check the Docker host's own
free space separately. Capacity can change between checks.

On a low reading, pause imports. If the first check fails, the loader has made
no changes to the target. During a run, the loader attempts to record the
failure. Follow the restart procedure above and repeat the read-only storage
check once capacity has been restored. Do not lower the limit to bypass a
real capacity alarm.

The second command creates separate `municipal_connection_*` and
`municipal_storage_*` databases. They remain available for inspection.
The test uses 28 stations on 23 August 2026 UTC, with 1,000 readings per batch.

| Scenario | Last confirmed | Validated before restart | Run state | Reason |
| --- | ---: | ---: | --- | --- |
| Connection loss | 3 | 4,000 | running | The worker loses its link after writing warnings and cannot save checkpoint 4 or its failure status. |
| Low space | 3 | 3,000 | failed | The temporary minimum exceeds the filesystem size. The guard blocks batch 4 before its first write. |

During the connection drill, expect `Could not record failure` followed by a
PyMongo connection error. The storage drill prints `MongoDB storage low`
with a simulated minimum above total capacity. Both can print
`Batch pipeline failed` on attempt 1. Treat these messages as expected only
inside the corresponding drill and only if both final checks pass.

The connection drill closes a temporary loopback relay used only by the
loader. The control client stays connected. A three-second lease applies only
to the interrupted test worker. The storage drill changes the threshold for
one process and restores it before retry. Neither test stops the database or
exhausts the disk. In ordinary operation the operator or scheduler initiates
the restart after resolving the fault.

For both runs verify attempt 2, automatic resume at batch 4, one completed
run per database, 8,064 raw and validated readings each, zero rejected rows
and 691 warnings checked against the readings. Expect `Connection recovery: PASS`
and `Storage recovery: PASS`. Archive `data/processed/operational_failures.txt`
after a successful run. Match the timestamp and database names to the terminal
because a failed drill can leave a previous report in place.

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

    82 passed, 20 skipped

See README section 11 to include the 20 optional database tests. With these enabled, expect 102 passing tests.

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