# Hourly temperature analysis and sensor outage

## What the city planner can compare

The synthetic network covers 28 sites from 1 July to 31 August 2026 in UTC. At 13:00, the warmest hour in the network-wide average profile, the seven industrial sites averaged 33.70 °C and the seven parks averaged 29.71 °C. The difference was 4.00 °C before rounding the two displayed means. A planner could use this comparison to select sites for field checks. The simulator assigns different temperature offsets to neighbourhoods, so this exercise cannot establish the cooling effect of trees.

| Site type | Sites | Mean over all hours (°C) | Mean from 13:00 to 14:00 UTC (°C) | Station-hours averaging at least 35 °C |
| --- | ---: | ---: | ---: | ---: |
| Industrial area | 7 | 27.76 | 33.70 | 945 |
| City centre | 7 | 27.27 | 33.22 | 739 |
| Residential district | 7 | 25.76 | 31.73 | 200 |
| Park | 7 | 23.76 | 29.71 | 0 |

Each group contributed 10,416 station-hours, including 434 observations for the 13:00 hour. The last column counts hourly means. The warning processor evaluates individual 15-minute readings, so its event counts answer a different question. The 35 °C threshold is illustrative.

## Evidence and calculation

The two reports from the summer database were checked together.

- `hourly_temperature_28stations_2026-07-01_62d.csv` contained 41,664 distinct station-hours (28 × 62 × 24). Each row reported four valid quarter-hour slots. All 166,656 temperature observations contributed. No slots were flagged as missing, duplicated, off-grid or invalid.
- `hourly_profile_28stations_2026-07-01_62d.csv` contained 672 station and clock-hour combinations (28 × 24). Recalculating each mean from the 62 matching hourly rows reproduced every profile value to four decimal places.

The neighbourhood figures above use unrounded station-hour means with equal weights. The overall network mean across all hours was 26.14 °C. The highest individual station-hour was 38.28 °C at Industrial Area 02 (`CITY-07`) on 20 July, from 13:00 to 14:00 UTC.

## Controlled loss of the hottest hour

The test deliberately selected the highest hour to show how missing data during extreme conditions can bias a comparison. The read-only simulation withheld the temperature sensor's 13:00, 13:15, 13:30 and 13:45 readings from the reporting process. It used the original observations again for the replay. The reference run used a separate MongoDB instance whose two baseline CSVs matched the exported study files byte for byte.

| Measure | Baseline | Outage | Replay |
| --- | ---: | ---: | ---: |
| Temperature readings visible to the report | 166,656 | 166,652 | 166,656 |
| Complete station-hours | 41,664 | 41,663 | 41,664 |
| Incomplete station-hours | 0 | 1 | 0 |
| Station-hours eligible for matched comparison | 41,664 | 41,636 | 41,664 |
| CITY-07 mean on 20 July at 13:00 UTC (°C) | 38.28 | Missing | 38.28 |
| Matched days at 13:00 UTC | 62 | 61 | 62 |
| CITY-07 mean across matched days at 13:00 UTC (°C) | 33.7014 | 33.6264 | 33.7014 |

During the outage, coverage still reached 99.9976%. The detail report retained the 27 unaffected means for that hour. To compare the same dates at every site, all 28 profiles for 13:00 excluded 20 July. The other 23 clock hours kept their full coverage. The selected site's profile fell by 0.0750 °C at the displayed precision. Excluding the same hour across sites preserves comparability, but it cannot remove the bias caused by losing a particularly hot hour.

## Operational conclusion

A coverage percentage alone can conceal the loss of a peak. The operator should check the missing station and time before publishing the profile. For a real outage, retrieve buffered observations if available, validate them and rerun the report. If the readings were never captured, preserve the gap and disclose it to planners.

Both CSVs matched the baseline byte for byte after the replay. This verifies report behaviour when previously withheld data becomes available again. The test did not interrupt a physical device, change stored records, exercise automatic batch recovery or test live warning delivery.

See [the operational runbook](operational_runbook.md#74-read-only-outage-exercise) for the reproduction command and evidence path.
