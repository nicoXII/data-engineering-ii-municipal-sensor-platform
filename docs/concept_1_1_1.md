# Project Report

## P1 | Concept

**Municipal Environmental Sensor Data Platform with Batch Storage and Near-Real-Time Warning Support**

**Task 1.1.1 | Choose a suitable database and store sensor data in batches**  
**DLBDSEDE02 – Project: Data Engineering**  
**Tutor:** Paul Libbrecht  

<br><br>

**Submitted by**  
Nico Kloditz  
Student ID: IU14091405  
Degree Programme: Bachelor of Science in Business Informatics  
E-Mail: nico.kloditz@iu-study.org  

**Date:** 27.08.2026

<div style="page-break-after: always;"></div>

# Table of Contents

1. Objective and Operational Purpose  
2. Use Case and Target Users  
3. Data Source and Sensor Data Model  
4. Data Quality Requirements  
5. Database Selection  
6. Lightweight Lambda-Inspired Architecture  
7. Near-Real-Time Warning Path  
8. Batch Processing Strategy  
9. Processed Data and Historical Reports  
10. Data Accessibility and Query Requirements  
11. Reliability, Scalability and Maintainability  
12. Portability and Containerization  
13. Implementation Plan  
14. Expected Result  
15. Reproducibility  
16. Relation to Previous Prototype  

<div style="page-break-after: always;"></div>

# Concept for Task 1.1.1  

## Municipal Environmental Sensor Data Platform with Batch Storage and Near-Real-Time Warning Support

## 1. Objective and Operational Purpose

The objective of this project is to design and implement a data engineering prototype for a municipality that collects environmental sensor data across the city. The municipality has installed sensors to measure environmental metrics such as temperature, humidity, smoke and other values. In the future, additional sensors may be added to measure further metrics such as carbon dioxide, noise or fine dust.

The project follows the assignment scenario: the collected data should provide city planners with better information to improve environmental conditions in the long term. In addition, the data should support a future front-end application that can quickly warn citizens if measured values exceed recommended limits.

The system therefore has two main purposes:

 1. **Near-real-time warning support**  
   Recent sensor readings are checked for warning-relevant values. If a value exceeds a defined threshold, a warning event is created. This output can later be used by a citizen-facing application.

 2. **Batch-based historical storage and reporting**  
   Sensor readings are stored reliably in MongoDB in controlled batches. The stored and processed data can be reused for historical reports and long-term analysis by city planners.

The project is implemented as a local prototype using Python, MongoDB, Docker Compose, Git and GitHub. Although the prototype runs locally, the architecture is designed with portability, maintainability and later scalability in mind.

The revised concept builds on selected technical experience from an earlier prototype. The previous prototype already demonstrated basic Python-based batch processing, MongoDB storage, Docker Compose usage and automated testing. However, the revised project has a broader operational purpose and explicitly considers reliability, data accessibility, batch recovery, future sensor types and front-end usage.

Although the concept uses a lightweight Lambda-inspired structure, the selected task remains Task 1.1: choosing a suitable database and storing sensor data in batches. The near-real-time warning path is included because the assignment scenario explicitly mentions a future citizen-facing warning application. The batch path remains the core implementation focus for reliable storage and historical analysis.

---

## 2. Use Case and Target Users

The system is designed for a municipal environmental monitoring use case.

The municipality collects environmental sensor readings from different locations in the city. The readings are relevant for two target groups:

| Target group                              | Purpose                                                                                            |
| ---                                       | ---                                                                                                |
| City planners                             | Analyze long-term environmental trends and identify areas with repeated environmental issues       | 
| Future citizen-facing warning application | Access recent warning-relevant measurements and inform citizens if recommended values are exceeded |
| Municipal data operations team            | Operate the data pipeline, check failed batches and monitor data quality                           |
| Environmental department                  | Review historical summaries and warning events                                                     |

The stored data is therefore not only archived. It is made available for concrete downstream use cases:

 - warning checks for recent values
 - historical reports for planners
 - sensor quality monitoring
 - long-term environmental trend analysis
 - future front-end queries

This follows the general Data Engineering principle that data systems should not only collect and store data, but also make data useful for organizational analysis and decision-making. The Data Engineering course book describes data engineering as designing and constructing systems that collect, store and analyze large amounts of data so that the data becomes useful to an organization.

---

## 3. Data Source and Sensor Data Model

No prepared sensor dataset is provided for the prototype. Therefore, the project uses a Python-based sensor simulator to generate synthetic municipal environmental sensor readings.

The generated data represents environmental measurements from several city locations. The data generation is reproducible and uses a fixed random seed where appropriate. This allows the same dataset to be recreated for testing and documentation.

The prototype simulates a subset of the original assignment scenario. The assignment mentions that approximately half a million measurements already exist. The prototype does not store half a million records by default, but the batch and database design considers larger datasets by using configurable batch sizes, indexes and an extendable document model.

### 3.1 Example sensor fields

Each reading contains fields such as:

| Field            | Description                                                     |
| ---              | ---                                                             |
| `measurement_id` | Unique identifier for the measurement                           |
| `sensor_id`      | Identifier of the sensor                                        |
| `station_id`     | Identifier of the sensor station or city location               |
| `timestamp`      | Date and time of the measurement                                |
| `location`       | City area or district                                           |
| `metric_type`    | Type of environmental measurement                               |
| `value`          | Measured value                                                  |
| `unit`           | Unit of measurement                                             |
| `status`         | Operational status, e.g. `OK`, `WARNING`, `CRITICAL`, `INVALID` |
| `quality_flag`   | Data quality result, e.g. `VALID`, `SUSPECT`, `FAILED`          |
| `source`         | Source of the measurement, e.g. simulator or import file        |

### 3.2 Example MongoDB document

```json
{
    "measurement_id": "M-20260823-000001",
    "sensor_id": "TEMP-001",
    "station_id": "STATION-CENTRAL-01",
    "timestamp": "2026-08-23T14:00:00",
    "location": "Central Park",
    "metric_type": "temperature",
    "value": 34.7,
    "unit": "C",
    "status": "WARNING",
    "quality_flag": "VALID",
    "source": "sensor_simulator"
}
```

This data model supports both known current sensor types and future sensor types. For example, the same structure can store temperature, humidity, smoke, carbon dioxide, noise or fine dust readings without requiring a complete redesign of a relational table structure.

---

## 4. Data Quality Requirements

Environmental sensor data must be checked before it is used for warnings or reports. Invalid, missing or duplicate data could lead to incorrect citizen warnings or misleading planner reports.

The prototype therefore includes validation and quality checks.

### 4.1 Validation checks

The following checks are planned:

| Check               | Purpose                                                                            |
| ---                 | ---                                                                                |
| Required fields	  | Ensure that fields such as sensor_id, timestamp, metric_type, value and unit exist |
| Numeric value check | Ensure that measurement values are numeric                                         |
| Plausibility check  | Detect values outside reasonable ranges                                            |
| Status check	      | Ensure only allowed status values are used                                         |
| Duplicate check	  | Prevent duplicate measurements with the same unique identifier                     |
| Missing data check  | Identify sensors that do not send data in the expected time window                 |
| Suspect data check  | Detect repeated identical values or unrealistic jumps                              |

### 4.2 Handling invalid data

Invalid records are not silently ignored. They are stored separately in a failed-data collection together with an error reason. This makes the system more transparent and maintainable.

Planned collection:

`failed_measurements`

Example failure reasons:

 - `missing_required_field`
 - `invalid_numeric_value`
 - `value_out_of_range`
 - `duplicate_measurement`
 - `unknown_metric_type`

---

## 5. Database Selection

MongoDB is selected as the database for this project.

MongoDB is a document-oriented NoSQL database that stores data in flexible JSON-like documents. This is suitable for the assignment scenario because the municipality already knows the structure of the first collected data, but future sensors may produce additional metrics with structures that are not yet fully known.

A relational database would also be possible for strictly structured sensor data. However, the assignment explicitly mentions that future sensors may measure additional metrics such as carbon dioxide, noise or fine dust, and that the structure of these data is not yet clear. A document-oriented database is therefore appropriate because it provides schema flexibility while still allowing indexed access to stored measurements.

The Data Engineering course book describes document-oriented databases as storing data in flexible documents such as JSON and highlights that document databases can support changing application needs. MongoDB is listed as an established document-oriented NoSQL solution.

### 5.1 Reasons for MongoDB

| Requirement                 | MongoDB fit                                                                       |
| ---                         | ---                                                                               |
| Flexible future sensor data | Document model allows additional fields                                           |
| Maintainable data model     | One measurement can be represented as one document                                |
| Python integration	      | Python dictionaries map naturally to MongoDB documents                            |
| Query support	              | Measurements can be queried by sensor, location, timestamp, status or metric type |
| Scalability	              | MongoDB can later be migrated to larger distributed or cloud-based setups         |
| Portability	              | MongoDB can be started locally with Docker Compose                                |
| Indexing	                  | Indexes can improve access for front-end and reporting queries                    |

### 5.2 Planned indexes

To support efficient access, the following indexes are planned:

 - measurement_id
 - sensor_id
 - station_id
 - timestamp
 - location
 - metric_type
 - status
 - quality_flag

Compound indexes are also planned for common query patterns:

 - station_id + timestamp
 - metric_type + timestamp
 - status + timestamp

These indexes are important because the planned front-end application and reporting scripts should not need to scan the whole database for every query.

---

## 6. Lightweight Lambda-Inspired Architecture

The project follows a lightweight Lambda-inspired architecture.

The Data Engineering course book explains that Lambda Architecture combines batch and stream processing. Batch processing supports historical analysis, while stream processing supports faster availability of recent data.

The prototype does not implement a full distributed production Lambda Architecture. Instead, it implements a local, lightweight version that demonstrates the principle with Python scripts and MongoDB collections.

The system separates incoming sensor data into two logical paths:

 1. Speed path / near-real-time warning path
 2. Batch path / historical reporting path

### 6.1 Architecture overview

Municipal sensors / sensor simulator
    ↓
Incoming environmental measurements
    ↓
Validation and quality checks
    ↓

Path A: Near-real-time warning path
    ↓
Threshold checks
    ↓
warning_events collection
    ↓
Future citizen-facing warning application

Path B: Batch processing path
    ↓
Batch grouping
    ↓
Batch run tracking and recovery
    ↓
validated_measurements collection
    ↓
environmental_summaries collection
    ↓
Historical reports for city planners

### 6.2 Prototype layers

| Lambda-inspired layer	| Prototype implementation                                           | 
| ---                   | ---                                                                | 
| Data source	        | Python sensor simulator or generated input file                    | 
| Speed layer	        | Warning processor checks recent measurements                       | 
| Batch layer	        | Batch pipeline stores validated measurements and creates summaries | 
| Serving layer	        | MongoDB collections and query/reporting scripts                    | 

The near-real-time path supports quick warning detection, while the batch path supports reliable storage, recovery and historical reports.

The prototype does not implement a full production streaming platform such as Kafka or Spark Streaming. Instead, it simulates near-real-time processing locally to demonstrate the architectural principle.

---

## 7. Near-Real-Time Warning Path

The warning path checks incoming or recently created measurements against defined threshold values.

The goal is not to build a production-ready public warning system. The prototype provides warning-support data that could later be consumed by a citizen-facing front-end application.

### 7.1 Example warning rules

Example threshold rules:

| Metric	  | Warning condition	              | Critical condition                    | 
| ---         | ---                               | ---                                   | 
| Temperature | value >= 35°C                     | value >= 40°C                         | 
| Smoke	      | value above recommended threshold | value far above recommended threshold | 
| CO₂         | value above recommended threshold | value far above recommended threshold | 
| Fine dust   | value above recommended threshold | value far above recommended threshold | 
| Noise	      | value above recommended threshold |	value far above recommended threshold | 

The exact values in the prototype are configurable and are used to demonstrate warning logic.

### 7.2 Warning event output

If a measurement exceeds a threshold, the system writes a warning event to the following MongoDB collection:

    warning_events

Example warning event:

```json
{
    "warning_id": "W-20260823-000001",
    "measurement_id": "M-20260823-000001",
    "station_id": "STATION-CENTRAL-01",
    "location": "Central Park",
    "metric_type": "temperature",
    "value": 36.2,
    "unit": "C",
    "warning_level": "WARNING",
    "created_at": "2026-08-23T14:00:05"
}
```
This collection represents the output that a future warning application could query.

---

## 8. Batch Processing Strategy

The batch path stores validated measurements in controlled groups instead of inserting every record individually.

Batch processing is suitable for the historical reporting part of the use case because planners need aggregated information over time, for example by hour, day, sensor station or city district.

### 8.1 Batch size

The batch size is configurable through an environment variable:

    BATCH_SIZE

Example:

    BATCH_SIZE=1000

For local testing, a smaller batch size can be used. For larger generated datasets, the batch size can be increased.

### 8.2 Batch run tracking

The revised system does not only insert batches. It also tracks batch execution status.

Planned MongoDB collection:

batch_runs

Example batch run document:

```json
{
    "batch_run_id": "BR-20260823-140000",
    "source": "sensor_simulator",
    "status": "completed",
    "started_at": "2026-08-23T14:00:00",
    "finished_at": "2026-08-23T14:00:12",
    "records_expected": 1000,
    "records_processed": 995,
    "records_failed": 5,
    "last_processed_measurement_id": "M-20260823-001000",
    "error_message": null
}
```

Possible statuses:

- running
- completed
- failed
- partially_completed
- restarted

This supports recovery and makes the batch process observable.

### 8.3 Checkpoint and recovery concept

If a batch fails, the system should not require a full restart from the beginning. Instead, it should use batch metadata and the last processed measurement ID to identify where processing stopped.

In the prototype, this principle is represented through the batch_runs collection and unique measurement identifiers.

---

## 9. Processed Data and Historical Reports

The system stores both raw or validated measurements and processed summary data.

This is important because city planners do not only need individual raw sensor readings. They need reusable historical summaries that support long-term environmental planning.

### 9.1 Planned MongoDB collections

| Collection	          | Purpose                                            | 
| ---                     | ---                                                | 
| raw_measurements        | Original generated or imported sensor readings     | 
| validated_measurements  |	Measurements that passed validation                |  
| failed_measurements     | Invalid or rejected records with error reason      | 
| warning_events	      | Warning-relevant values for future front-end usage | 
| batch_runs	          | Batch execution metadata and recovery status       | 
| environmental_summaries |	Aggregated historical data for planners            | 

### 9.2 Example historical summaries

The batch pipeline can create summaries such as:

 - average temperature per location per hour
 - maximum smoke value per station per day
 - number of warning events per district
 - missing readings per sensor
 - average fine dust value per location

These summaries can later be used for reports, dashboards or exports.

---

## 10. Data Accessibility and Query Requirements

The assignment states that the data should be accessible and usable by planned front-end applications. Therefore, the prototype includes query and reporting scripts that demonstrate how stored data can be consumed.

### 10.1 Planned query requirements

| Query                                           | Target user                |
| ----------------------------------------------- | -------------------------- |
| Show latest readings per station                | Warning application        |
| Show active warning events                      | Warning application        |
| Show all warning events in the last 24 hours    | Municipality / application |
| Show historical averages by location and metric | City planners              |
| Show failed measurements and error reasons      | Data operations team       |
| Show missing or suspect sensor data             | Data operations team       |
| Show batch run status                           | Data operations team       |

### 10.2 Planned query scripts

Planned scripts:

 - query_environmental_data.py
 - generate_planner_report.py
 - verify_mongodb_data.py

These scripts demonstrate that the stored data is not only present in the database, but also accessible and usable for the planned use cases.

---

## 11. Reliability, Scalability and Maintainability

Reliability, scalability and maintainability are used as design criteria for the revised prototype.

### 11.1 Reliability

Reliability is addressed through:

 - validation before storage
 - failed-record handling
 - batch run status tracking
 - checkpoint/restart concept
 - duplicate prevention using unique IDs
 - logging of errors and processing results
 - separation of validated and failed records

Relevant failure scenarios include:

| Failure scenario          | Planned handling                             |
| ------------------------- | -------------------------------------------- |
| Invalid sensor value      | Store in `failed_measurements` with reason   |
| Missing required field    | Reject record and store error reason         |
| Duplicate measurement     | Prevent duplicate insertion                  |
| Batch fails               | Mark batch as failed and support restart     |
| MongoDB unavailable       | Stop processing and log connection error     |
| Sensor stops sending data | Mark as missing or suspect in quality checks |
| Too many records          | Process in configurable batches              |

### 11.2 Scalability

The local prototype is intentionally small, but the design considers larger datasets.

Scalability is addressed through:

 - configurable batch size
 - indexed MongoDB collections
 - separation of raw, warning and summary data
 - batch-based processing instead of one-by-one writes
 - possibility to migrate MongoDB to a distributed or cloud-based setup
 - future option to replace the local simulator with a message broker such as Kafka

The assignment mentions a long-term distributed system across many nodes. MongoDB is suitable for this direction because it can be operated locally in the prototype and later moved to larger setups.

### 11.3 Maintainability

Maintainability is addressed through:

 - modular Python components
 - readable configuration through .env
 - Docker Compose for reproducible local setup
 - automated tests
 - clear documentation
 - operational runbook
 - separation of responsibilities between modules

Planned modules:

| Module                        | Responsibility                                         |
| ----------------------------- | ------------------------------------------------------ |
| `sensor_simulator.py`         | Generate synthetic municipal sensor readings           |
| `data_validator.py`           | Validate required fields, value types and plausibility |
| `stream_warning_processor.py` | Detect warning-relevant recent measurements            |
| `batch_processor.py`          | Split validated data into batches                      |
| `batch_run_tracker.py`        | Track batch status and recovery metadata               |
| `mongodb_client.py`           | Manage MongoDB connections and write operations        |
| `batch_pipeline.py`           | Execute the batch storage pipeline                     |
| `create_indexes.py`           | Create MongoDB indexes                                 |
| `query_environmental_data.py` | Provide example queries for front-end/reporting usage  |
| `generate_planner_report.py`  | Generate historical summaries for planners             |

---

## 12. Portability and Containerization

The prototype uses Docker Compose to run MongoDB locally. This avoids a manual MongoDB installation and makes the database environment reproducible on other systems.

The prototype will include:

 - `docker-compose.yml`
 - `.env.example`
 - `requirements.txt`
 - `README.md`

These files make the project easier to run, review and migrate.

---

## 13. Implementation Plan

The implementation will be developed in several steps.

Step 1: Project structure and configuration

 - create clean project folder
 - initialize Git repository
 - define `.env.example`
 - define `requirements.txt`
 - create Docker Compose setup for MongoDB

Step 2: Sensor data simulation

 - generate synthetic municipal environmental sensor readings
 - include several stations, locations and metric types
 - create reproducible data for testing

Step 3: Validation and quality checks

 - validate required fields
 - check numeric values
 - check plausible ranges
 - separate invalid records

Step 4: Near-real-time warning path

 - evaluate recent measurements against threshold rules
 - create warning events
 - store warning events in MongoDB

Step 5: Batch storage path

 - group validated records into configurable batches
 - write batches to MongoDB
 - track batch status
 - support checkpoint/recovery concept

Step 6: Processed summaries and reports

 - create environmental summaries
 - generate simple planner report output
 - demonstrate historical reuse of processed data

Step 7: Query and verification

 - verify inserted data
 - query warnings
 - query latest readings
 - query historical summaries
 - query failed records and batch status

Step 8: Tests and documentation

 - add unit tests
 - document run commands
 - document operational routine
 - prepare evidence for portfolio submission

---

## 14. Expected Result

The expected result is a runnable local data engineering prototype that demonstrates how municipal environmental sensor data can be processed, stored and accessed.

A successful run should show that:

 - synthetic municipal sensor readings were generated
 - records were validated
 - invalid records were separated
 - warning-relevant values were detected
 - validated data was stored in MongoDB in batches
 - batch run status was tracked
 - historical summaries were created
 - stored data could be queried for front-end and reporting use cases
 - automated tests passed

The project result should prove that the system does more than store data. It should show that the data is reliably stored, quality-checked, accessible and reusable for the two main use cases from the assignment:

 1. warning support for citizens
 2. historical environmental reports for planners

---

## 15. Reproducibility

The project is designed to be reproducible.

Planned setup commands:

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    docker compose up -d
    python -m src.sensor_simulator
    python -m src.stream_warning_processor
    python -m src.batch_pipeline
    python -m src.query_environmental_data
    python -m src.generate_planner_report
    pytest

---

## 16. Relation to Previous Prototype

This revised concept builds on selected technical experience from an earlier prototype. The earlier prototype demonstrated the basic feasibility of Python-based batch processing, MongoDB storage, Docker Compose usage and automated tests. It also used a modular structure with separate components for data generation, loading, validation, batching and database access.

However, the previous approach focused too strongly on storing generic sensor data in MongoDB. The revised concept is redesigned around the municipality scenario from the assignment. The new design explicitly includes:

 - operational purpose
 - target users
 - front-end access requirements
 - near-real-time warning support
 - historical reports for city planners
 - batch run tracking
 - recovery concept
 - failed-record handling
 - MongoDB indexes
 - scalability and portability considerations

Therefore, the project reuses selected technical foundations but redesigns the concept, architecture, data model and operational behavior.