# Does a 5% weight on the historical mean transfer to a different series?

The [unemployment replay](vintages.md) suggested this weight only after the outcomes were known. Here we freeze it before scoring a separate measurement. The new series has similar units and long real-time coverage. No unemployment observations enter this study. Both series reflect the U.S. economy, so common shocks are possible. This is a retrospective transfer test. Only documentation, structure, coverage, units, release agreement and checksums have been checked on the new series before registration.

## Historical information available to the forecaster

Use the Federal Reserve Bank of Philadelphia's [manufacturing capacity utilization (CUM)](https://www.philadelphiafed.org/surveys-and-data/real-time-data-research/cum), seasonally adjusted, in percentage points. As the [collection notes](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/real-time-data/data-files/documentation/doc_capu.pdf) explain, each monthly vintage is tied to the actual release, whose day varies. Use exactly these files.

| Workbook | SHA-256 |
| --- | --- |
| [Monthly histories](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/real-time-data/data-files/xlsx/cumMvMd.xlsx) | `517b5ee9b55f9475ca82a51ad27663d284f2339c48cc5fe423b3cd221e09edc7` |
| [Official release table](https://www.philadelphiafed.org/-/media/FRBP/Assets/Surveys-And-Data/real-time-data/data-files/xlsx/cum_first_second_third.xlsx) | `45c2eaa2a14f5f140da5b5c6010506884314e5845ce1b08a126e328a96c3d20b` |

Check every February vintage y from 1986 through 2026. Its last month must be January y, the preceding January vintage must end in December y−1, and the new observation must equal the separate table's First value. For each February column take January values for y−29 through y from that column alone. The archive starts too late to supply 30 Januaries before the February 1986 vintage. In February 1997 only 1969–1997 are available in that window. Keep 1997 as an outcome and skip **only the 1998 forecast** because 1968 is missing from its origin. No imputation.

Pin all 1,229 selected values including the 29 in 1997. Hash ASCII lines `vintage_year,observation_year,tenths` in ascending year order with LF and no header, using integer tenths of a percentage point. SHA-256 must equal `acb9cc923ee38b4e78aff18b097a9dddc3ecdfadc21d1567e5ec382af453649d`. Updated downloads require explicit opt-in and identical frozen data and release checks.

## Fixed predictions and decision

For target January t use the February release in t−1. Let L be January t−1 and M the mean of those 30 Januaries as known then. Forecast **(19L + M) / 20**. Only after forecasting, compare with January t in the February t release. The observations are one year apart. The forecast horizon is shorter than a full year. Use L and M separately as the two baselines. Record the earlier (3L + M) / 4 as a descriptive comparator only.

Keep two disjoint target periods, **1987–2006** (19 forecasts, omitting 1998) and **2007–2026** (20 forecasts). The primary forecast must have strictly smaller mean absolute error than each baseline in each period. A tie fails. No pooled rescue, weight search, alternate series or further exclusions. Use exact rational arithmetic. Publish annual inputs as L and the 30-year total, predictions, first releases, period errors, paired wins, ties and losses. Test constant inputs, changing data, release timing, missing years and isolation from future revisions. Replay the decision offline from the public rows. Overlapping histories and serial correlation preclude treating years as independent replications. Neither a pass nor a failure establishes general forecasting ability.
