# Municipal sensor platform | Import benchmark and capacity planning

**Phase 2 • Task 1.1 • Local measurement on 21 December 2026**

The prototype imported 499,968 readings from 84 simulated sensors in **50.38 seconds**. All 62 daily imports passed the warning checks. If the municipality keeps these readings and adds three further years at the same rate, the database would hold **9,330,048 readings** and occupy an estimated **2.51 GiB** including indexes. This estimate covers one database copy.

## What the benchmark measured

The [recorded results](evidence/benchmark_2026-12-21.csv) contain one run per case on macOS (arm64), Python 3.14.3, PyMongo 4.18.1 and MongoDB 7.0.50. Each case used a fresh database and a maximum batch size of 1,000. The two one-day samples cover 23 August 2026. The summer sample covers 1 July through 31 August 2026, inclusive, in UTC.

| Metric | 12 sensors, 1 day | 84 sensors, 1 day | 84 sensors, 62 days |
| --- | ---: | ---: | ---: |
| Validated readings | 1,152 | 8,064 | 499,968 |
| Completed batches | 2 | 9 | 558 |
| Warning events | 389 | 691 | 49,935 |
| Import time (s) | 0.2063 | 0.7714 | 50.3752 |
| Readings per second | 5,583.65 | 10,454.02 | 9,924.88 |
| Peak Python RSS (MiB) | 45.86 | 73.23 | 74.78 |
| Median query latency (ms) | 0.4254 | 0.4562 | 0.6291 |
| 95th percentile query latency (ms) | 0.4782 | 0.7765 | 0.9119 |
| Allocated space including indexes (MiB) | 0.89 | 2.54 | 137.81 |

Each case stored as many raw documents as validated readings. The benchmark recorded no rejected readings or failed daily runs. The consistency check compared the stored warning events with the validated measurements for each UTC day. These clean inputs do not test recovery from interrupted writes or faulty sensors.

### Implications for the municipal operator

- **Daily processing.** At 15-minute intervals, each sensor contributes 96 readings per day. The loader starts a new batch sequence each day, so 8,064 readings yield eight full batches and one batch of 64. Across 62 days this gives 558 batches. The summer run averaged 0.813 seconds per daily import. The one-day test took 0.771 seconds. Both observations leave considerable time before a 06:00 report following a midnight import. The test excluded scheduling delays, verification, disk synchronisation and report generation.
- **Memory and throughput.** For the same 84-sensor network, a 62-fold increase in readings raised peak Python memory by 1.55 MiB (2.12%). Processing one day at a time kept the Python working set similar in these runs. Throughput fell by 5.06%. One run per case cannot establish a trend or a maximum sustainable rate. RSS excludes Docker and MongoDB.
- **Access for applications.** The client retrieved the latest 20 temperatures at one site 100 times after ten warm-ups. The 95th percentile rose from 0.7765 to 0.9119 ms between the city and summer runs. This measures a narrow, warm lookup. The next performance test should time hourly aggregation across stations. A fast read cannot establish how quickly citizens receive a warning.
- **Seasonal bias.** The summer sample produced 49,935 threshold events, or 9.99% of readings. Synthetic summer conditions and illustrative thresholds make that fraction unsuitable for predicting annual warning counts. Raw and validated readings, event documents and run logs all contribute to the measured storage rate.

## Capacity over one to three years

Assume 84 sensors, 96 readings per sensor per day, 365 days per operating year, no deletion and unchanged indexes. Count each observation once even though the database holds both a raw and a validated copy. The summer data represents 16.99% of one year and 5.66% of three years by reading count.

The server reported 66,150,400 bytes for collections and 78,352,384 bytes for indexes after synchronisation. Indexes consumed **54.22%** of the total. The estimate uses the original byte counts to avoid accumulating rounding errors.

- Daily readings = 84 × 96 = 8,064.
- Allocated growth = (66,150,400 + 78,352,384) ÷ 62 = 2.223 MiB per day, or about 289 bytes per reading across the database.
- Projected allocation in GiB = 144,502,784 × retained days ÷ 62 ÷ 1,073,741,824.

### Growth from an empty database

| Operating years | Days | Readings | Batches | Collections (GiB) | Indexes (GiB) | Total (GiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 365 | 2,943,360 | 3,285 | 0.363 | 0.430 | 0.792 |
| 2 | 730 | 5,886,720 | 6,570 | 0.725 | 0.859 | 1.585 |
| 3 | 1,095 | 8,830,080 | 9,855 | 1.088 | 1.289 | 2.377 |

Totals use unrounded inputs. Each additional leap day contributes 8,064 readings, nine batches and about 2.22 MiB.

### Retaining the initial 62 days

The assignment starts with roughly half a million existing measurements. The table below counts the 62-day sample once as opening stock and adds non-overlapping years. The final column illustrates a planning assumption of 20% free capacity, calculated by dividing projected allocation by 0.80.

| Additional years | Retained days | Retained readings | Allocated (GiB) | Capacity with 20% free (GiB) |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 427 | 3,443,328 | 0.927 | 1.16 |
| 2 | 792 | 6,386,688 | 1.719 | 2.15 |
| 3 | 1,157 | 9,330,048 | 2.511 | 3.14 |

For example, a 3 GiB budget for collections and indexes would reach 80% utilisation after about 1,106 total days, or 1,044 further days with the initial sample retained. The actual limit depends on the assigned disk budget. Allow separate capacity for the journal, backups, replicas, Docker overhead and any future hourly summaries.

The municipal data engineer should record collection and index sizes weekly, compare observed growth with the estimate and review the remaining time before the capacity threshold. If growth accelerates, check index usage, warning frequency and retention before expanding storage. Recheck the estimate after winter data arrives or the sensor network changes.

## Next validation for city planners

At 28 sites with one temperature sensor each, complete data should yield 672 hourly station means per UTC day and 41,664 over the summer sample. Require four distinct quarter-hour slots for each station-hour and flag incomplete hours. Compare matching hours across sites and measure the actual query time. This would test the planning task directly and reveal gaps that a successful warning consistency check could miss.

The [benchmark procedure](benchmark.md) describes how to repeat the run. Use fresh database suffixes for independent measurements and report their spread. The current benchmark supplies an initial estimate for a local prototype. It does not establish a multi-year service guarantee.
