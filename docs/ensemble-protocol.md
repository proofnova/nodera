# Can a fixed blend of persistence and a damped trend improve annual forecasts?

The [global replay](history-protocol.md) and [three transfer replays](transfer-protocol.md) already evaluated a coordinator that picked one moving average using recent errors. Its published results, including worked examples, are known. Both studies missed their overall criteria. Preserve them. This retrospective follow-up fixes **one** alternative before calculating its scores. Neither the data nor the evaluation periods are unseen. Publish this plan, then freeze the implementation and synthetic tests before running it on the observations. Record both commits with the results.

## Fixed inputs and times

Use only the two existing annual tables, with SHA-256 after normalizing CRLF to LF.

| File | SHA-256 |
| --- | --- |
| [Global](../reports/history/annual.csv) | `967742515b257dd96c22c94dc9ae59348347154c9d77884f611c208daec7b261` |
| [Transfer](../reports/transfer/annual.csv) | `1176cb79de781099c60cae058cd116ff81f9b2fabeafcdf63f38c61e307d6de9` |

Require one ordered row per year from 1880 through 2020 and the original columns. Reject mismatched digests or malformed data. Forecast each record separately. Global, northern and southern NASA GISTEMP v4 annual land–ocean anomalies use °C relative to 1951–1980. The NOAA Atlantic HURDAT2 series counts distinct cyclones reaching hurricane status per season. The earlier protocols define the extractions.

Forecast **one year ahead** for every target year from 1921 through 2020. For year t only observations through t−1 are available. Carry history across all boundaries. Report 1921–1945 and 1946–1970 as historical context. Split the more recent 50-year block from the earlier studies into **1971–1995 and 1996–2020** to check whether a gain persists across both halves. Those two periods per series give eight primary comparisons. Publish all sixteen series-period results and all 400 annual predictions.

## One fixed rule

Let L be the last observation, A the mean for t−5 through t−1 and B the mean for t−10 through t−6. The two five-year means are centered five years apart. Extrapolating their annual slope (A−B)/5 from the center of A to t would advance three years. Halve that adjustment to limit the influence of noise, then give persistence and the adjusted level equal weight.

- Damped estimate D = A + 3(A−B)/10.
- Ensemble E = (L + D)/2.

No coefficients are fitted. Keep fractional values, including hurricane forecasts, without clipping. Do not tune, select variants, change periods or exclude years after observing results.

## Decision and checks

Compute mean absolute error (MAE) over exactly 25 forecasts per cell in the original units. **Adopt for this replay only if E has strictly lower MAE than both L and the trailing 30-year mean in every one of the eight primary cells.** An exact tie with either reference fails that cell. A single failure rejects adoption. There is no pooled score or minimum margin beyond strict improvement.

Also report the trailing 5- and 10-year means and the earlier coordinator, which chooses among 1, 5, 10 and 30 years by lowest MAE on the preceding ten completed years, preferring the shorter window on ties. Compute every past forecast with its own prior observations. These three comparisons and the earlier periods do not affect adoption. For each comparator show MAE, the signed difference (ensemble MAE minus comparator MAE) and counts of years with smaller, equal and larger ensemble absolute error. Use exact fractions for predictions, errors and decisions. Decimals are for display only.

Before scoring, test invented constant and linear histories against hand calculations. Change a target and its entire suffix, including at period boundaries, and require all forecasts through that target to stay fixed. Verify that a changed past value can affect the next prediction. Test strict ties, a single failed cell, omission of a year and detection of altered output. Regenerate the CSV and JSON offline when checking published results.

The hemispheres contribute to the global series. Years and adjacent blocks are dependent, and storm detection has changed over time. Revised observations may differ from what was available in real time. The exercise supports no significance test, independent replication, climate mechanism, general superiority or prospective performance claim.
