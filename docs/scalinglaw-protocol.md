# Do softened size and shape constraints travel to a new dataset?

The previous [eight-label study](adaptation-protocol.md) missed its target. Preserve that decision. Separate retrospective model development from the following external test. People choose the input order and the physical analogy. The recipient fits the parameters from its own eight examples. We evaluate predictive accuracy, not causal effects or discovery of a new law.

## Development history

We used all 100 earlier abalone folds during development. For inputs x and h, let u = ln x and v = ln(h/x). On those abalone folds we tried 32 settings around a size exponent of 3. The shape centers were 0.25, 0.5, 0.75 and 1. Each used seven pairs of penalties (1000,1000), (0.125,0.125), (0.03,0.03), (0.25,0.25), (0.125,0.025), (1,0.05), (1,0.5) and one more setting (0.25,0.125) trimming one residual at each end when fitting the intercept. The best pooled MAE was about 0.07783, 7.28% below local grid search. This is a tuned result. Reproduce it on the exact original splits, disclosing every setting. It cannot decide the new study.

## Fixed estimator and comparison

Fit a donor using all 31 trees, the original [measurement inputs](measurements-protocol.md) and `laws.best`. With donor powers a and b, fit an intercept c, size s and shape t on local training data only. Minimize

`sum((ln y − c − s u − t v)²) + (s − a − b)² + 0.5 × (t − b/2)²`.

The donor suggests how strongly the target scales with overall size. Reduce its proposed shape exponent by half before fitting. Exponentiate once without bias correction or clipping. Compare to all four earlier methods on the same labels. These are local grid search, unmodified transfer, the previous recipient choice and unconstrained continuous log-linear regression. If the continuous model is singular, report the affected count and compare only on matched runs. Include the simple fixed formula with s=3, t=0.5, intercept fitted locally, to expose what updating the two powers adds. That formula is equivalent to fixing this donor's prior centers. We cannot attribute a gain to communication over someone supplying the same prior by hand.

## Independent data and split

Use the [Palmer penguins data](https://allisonhorst.github.io/palmerpenguins/reference/penguins.html) collected by Palmer Station LTER and Kristen Gorman and prepared by Horst, Hill and Gorman. The [CC0 release](https://raw.githubusercontent.com/allisonhorst/palmerpenguins/8957207b78d6ccd1b4654a9dd9c9041b657478ab/inst/extdata/penguins.csv) has SHA-256 `f204db2c753b0937caac3cb35258562c14f073e4bbc76be24b4c51ce22767a93`. Before registration we checked variable definitions, file structure, missing counts and distinct inputs. No predictions or errors on these data have been calculated.

Predict body mass in grams from flipper length x and the geometric mean h of bill length and depth, all in mm. These are body-size proxies, not three orthogonal axes. Exclude only the two records with missing measurements. Retain all three species and all positive extremes, with no access to species, sex, year or island in the learner. Compute h rounded to eight decimals. The input key is `x,h`, both with eight digits after the decimal point. Use the [previous split algorithm](../tools/study_adaptation.py) without changing the number of labels, repeats or folds. Sort unique keys by their ASCII SHA-256, assign zero-based rank modulo five, and always hold identical inputs together. Per fold and repeat r from 0 to 19, sort the other keys by SHA-256 of `r|key`, take eight and use the first observation per key. Never use unselected weights for fitting.

**One primary decision.** Keep the original threshold. Require at least 5% lower pooled mean absolute error than local grid search on the new data, and strictly lower error on at least four of five folds pooled across repeats. Report every method, all folds and paired wins, ties and losses. Compare aggregate error sums before formatting and confirm rounding does not change decisions. Count the 342 observations only once when describing sample size. The 6,840 predictions reuse observations. No significance claim, tuning on penguin outcomes, selection of a preferred species or unreported replacement sample.
