# Does the same error-sharing rule transfer to three other annual records?

The [original global temperature replay](history-protocol.md) missed its primary criterion. Keep that result. This follow-up fixes the records, transformations, comparisons and decision rule before scoring the additional series. We have inspected the source formats, year coverage, annual field availability, storm identifiers and record structure. These are retrospective tests with already published observations.

## Inputs fixed before scoring

Use the numerical observations for 1880–2020 inclusive from each of the following snapshots, retrieved 2027-01-01. SHA-256 values refer to the entire downloaded file, before extracting the study years.

| Record | Official download | SHA-256 |
| --- | --- | --- |
| NASA GISTEMP v4 Northern Hemisphere | [Land–ocean CSV](https://data.giss.nasa.gov/gistemp/tabledata_v4/NH.Ts%2BdSST.csv) | `3a40a7a9b7088d29cb34363984210eb51a1ded8b8e18b34eb9e4c4e6a5a4f6d6` |
| NASA GISTEMP v4 Southern Hemisphere | [Land–ocean CSV](https://data.giss.nasa.gov/gistemp/tabledata_v4/SH.Ts%2BdSST.csv) | `3abc5f5f5626f49a83a31ffd24789cc18648e490c4958be6159d85a5d5476e6f` |
| NOAA National Hurricane Center, Atlantic HURDAT2, 1851–2025 | [Best tracks, file dated 2026-09-23](https://www.nhc.noaa.gov/data/hurdat/hurdat2-1851-2025-092326.txt) | `75202780ce56c8458f16fbef5fb8a026b99b00878dbb95c458211b3e6ef125b4` |

- Read the [GISTEMP team's two hemispheric land–ocean tables](https://data.giss.nasa.gov/gistemp/data_v4.html) separately. Use the annual `J-D` anomaly in degrees Celsius relative to 1951–1980. Require one numeric observation per year, in order. Do not reconstruct annual values from monthly columns.
- Use the [National Hurricane Center archive](https://www.nhc.noaa.gov/data/) and its [Atlantic format description](https://www.nhc.noaa.gov/data/hurdat/hurdat2-format-atl-1851-2021.pdf). Assign each unique Atlantic cyclone ID to the year in its header. Read exactly the declared number of track records. Count the cyclone once if at least one record has status `HU` in the fourth field. Include all listed observation times. Do not count individual fixes or infer hurricane status from a wind threshold. A season with records but no qualifying cyclone counts as zero. Reject duplicate IDs, truncated records and any missing study year. The target is the recorded hurricane count per season. Retain fractional forecasts.
- Stop on a source hash mismatch, missing inputs or a malformed study record. Publish the three extracted annual series so later revisions of the official downloads cannot silently change the comparison.

## Forecasts and decision

Apply the [original coordinator](../tools/study_history.py) separately to each series. No information is pooled across series. Each year, the four forecasts are the means of the preceding 1, 5, 10 and 30 observations. Choose the one with the smallest mean absolute error over the preceding ten completed years, breaking exact ties in favor of the shorter window. Compute each past forecast with information strictly preceding its own target. Update all four error histories after the observation. Use exact arithmetic for selection, error comparisons and the final decision.

Evaluate **1921–1970** and **1971–2020** for each record, carrying history across the boundary. Publish all four forecasts, the choice, the selected forecast and the observation for each year. For every series and block, report the coordinator and all four fixed methods' mean absolute errors in the target's own units. Report how often the coordinator's absolute error is smaller, equal or larger than each fixed method's.

The criterion for a series is strictly lower coordinator mean absolute error than **both** the previous year and the fixed 30-year mean in **both** blocks. The overall transfer criterion requires all three series to pass. Report all six block outcomes, including the 5- and 10-year comparisons, even if the overall criterion fails. No exclusions, tuning, pooling across units, significance tests or replacement series.

## Limits

The hemispheres contribute to the original global temperature series. They are related checks within the same data product. The hurricane record measures a different phenomenon and comes from a separate agency archive, but shares historical years and climate influences. [NOAA describes changes in storm detection](https://www.aoml.noaa.gov/hrd/tcfaq/F2.html), especially before systematic aircraft and satellite surveillance. All three records may contain revisions unavailable to a forecaster at the time. Consecutive observations and blocks are dependent. These comparisons cannot establish independent replication, prospective accuracy, causal mechanisms or general scientific progress.
