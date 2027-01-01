# Can a shared history of forecast errors help the next forecaster?

This is a retrospective exercise with a widely known series, fixed here before scoring the methods. It joins the [NASA GISTEMP v4 land–ocean record](https://data.giss.nasa.gov/gistemp/data_v4.html) and the [engineering practice of checking a product in its intended use](https://www.nasa.gov/reference/5-4-product-validation/). The [CSV](https://data.giss.nasa.gov/gistemp/tabledata_v4/GLB.Ts%2BdSST.csv) header, year coverage and availability of the annual column have been checked. Its download has SHA-256 `ce80db83cf8cb6ecd1c4eb64bade7d5c50f0e27436cba01f3c8cbce64fbbb342`.

## Information available at each step

Read only the global annual `J-D` anomaly in degrees Celsius relative to 1951–1980, from 1880 through 2020 inclusive. Publish those 141 numerical inputs for reproducibility as the download can change. Stop on any gap or duplicate year. This is one revised historical series. Earlier releases of the observations and the actual information available when forecasts would have been made may differ.

Four simple forecasters use the mean of the previous 1, 5, 10 or 30 years. At the start of each target year a coordinator picks the forecaster with the smallest mean absolute error over the previous ten completed years, preferring the shorter window on exact ties. Each previous prediction must also have used only its own preceding observations. Use exact arithmetic for ranking and comparisons. No trend tuning, external variables or future observations enter a choice. After scoring a year, make all four errors available for later decisions.

## Evaluation

Use 1921–1970 and 1971–2020 as two consecutive 50-year blocks, continuing to learn across the boundary. For each year publish all four predictions, the choice and the observation. Report mean absolute error in degrees Celsius for every method and counts of smaller, equal and larger absolute errors against each fixed method per block. The primary criterion is a strictly lower mean absolute error for the coordinator than **both** the previous year alone and the fixed 30-year mean in **each** block. Also show the five- and ten-year comparisons regardless of outcome. No change of controls or exclusions after scoring.

These are dependent annual observations, so there is no independent-pairs sign test or statistical replication claim. A passing result would show a benefit against two fixed references in this historical replay. It cannot establish a climate mechanism, reliable future predictions, the speed of scientific discovery or universal superiority over simple methods.
