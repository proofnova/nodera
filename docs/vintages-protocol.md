# Can a modest pull toward the long-run mean beat both forecasts using real-time data?

[Earlier annual comparisons](ensemble-protocol.md) used revised histories. This follow-up uses a new series and the information available at each forecast date. It is a retrospective replay. We checked the documentation, archive structure, date coverage, numeric encoding and checksums before publication. We have not computed forecasts or errors on these observations.

## Frozen data and dates

Use the Philadelphia Fed's [real-time unemployment series RUC](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/ruc), U.S. seasonally adjusted monthly civilian unemployment in percentage points. Its [notes](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/real-time-data/data-files/RUC/specific_documentation_RUC.pdf) define Q1 vintages as information available on February 15. The downloaded [rucQvMd.xlsx](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/real-time-data/data-files/xlsx/rucQvMd.xlsx) has SHA-256 `6d71ed02af7c0615104702115554c99f52e470a022c461b6acb56d5c8c5c4072`.

Pin the 41 Q1 vintages for 1985 through 2025. Each must end in January of its own year, with that January absent in the preceding Q4. For each vintage y take the 30 January observations from y−29 through y in that column only. Encode each as an integer number of tenths of a percentage point, one ASCII line `vintage_year,observation_year,tenths` with LF, no header, both years ascending. The 1,230-line SHA-256 is `bc66dd6a802199ee1b80b9c585486bafa59f5de1d4806f3631af49443c6d625f`. A later workbook is acceptable only by explicit opt-in if its selected observations and release checks are identical.

For each target January t from 1986 through 2025, issue a prediction from the February 15 vintage of t−1. The most recent observed January is exactly one year before the target. Score against January t as recorded in its first quarterly vintage, February 15 of t. Never substitute a later revised series. This is a year between observations and between archive snapshots, not a full year between the forecast date and the target month. Keep all years, including disruptions. Do not use other months, series, future revisions or target outcomes as inputs.

## Forecasts and decision

Let L be the latest available January and M the mean of the 30 available Januaries. Use **(3L + M) / 4** as the only candidate. This is a fixed partial return to the historical mean. No parameters are fitted. Also record the [earlier damped ensemble](ensemble-protocol.md) for context only. With A the latest five-January mean and B the preceding five-January mean it is (L + A + 3(A − B)/10) / 2. Its results cannot change the primary decision.

Evaluate **1986–2005** and **2006–2025** separately, 20 forecasts each. Require a strictly smaller mean absolute error than both L and M in each period. Any tie or failure rejects the overall criterion. No pooled rescue, alternate windows or post-hoc exclusions. Use exact rational arithmetic for all predictions, comparisons and errors. Publish annual forecast inputs as window sums and the latest rate, all predictions and the first-vintage outcome, then report each period's errors and yearly wins, ties and losses.

Check a constant series, a changing series and sensitivity to changes in the target and later releases. Recompute the full decision offline from the annual aggregates. These dependent years support no independent-significance claim. This replay cannot demonstrate future success or general forecasting ability, and does not revise earlier study decisions.
