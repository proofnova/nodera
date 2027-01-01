# Does practice with ChatGPT hints improve a repeated mathematics test?

This is a retrospective reanalysis of the [Pardos and Bhandari experiment](https://doi.org/10.1371/journal.pone.0304013). The original paper already reports results. We inspected the methods, archive schema, completeness and arm sizes before freezing this analysis. We have not computed the contrasts below. This is a commitment before our reanalysis, not a prospective registration of the original experiment.

## Population and measurements

Use only [Figshare version 1](https://doi.org/10.6084/m9.figshare.23935269.v1), file 41974569, SHA-256 `e6801fb72e0642df548d63fa75ec3487e3b4b283df5759ba2b70d7e2e41289c4`. Require 274 unique anonymous learners across four lessons. Include all 98 ChatGPT, 90 no-hint and 86 human-tutor completers. Each learner took the same three questions before and after five practice problems. Recover integer correct counts from the archived proportions, allowing only rounding. Recompute changes from the two scores. Publish only lesson-by-arm counts for each pair of pre/post scores. Do not export IDs, timings or individual records.

Report the 120 exclusions among 394 recruits from the paper, by arm (36 ChatGPT, 41 no hint, 43 human tutor). The release omits incomplete participants. Do not impute them or report an intention-to-treat estimate. Show a separate worst-to-best range for the unstratified all-recruit difference by allowing every missing learner's gain to range from −1 to +1.

## Primary comparison

For each learner, gain is (post correct minus pre correct) divided by three. Compare ChatGPT with no hints within each lesson. Weight each lesson difference in mean gain by `nA × nB / (nA + nB)`, normalized across the four lessons, where A and B are the two completer groups. Use the same weights to show pre-test and post-test differences separately and report every lesson. The unit is a learner.

Test the sharp null of exchangeable arm labels within each lesson among completers, conditional on observed group sizes. Compute the exact one-sided probability of a weighted difference at least as large as observed. With these weights the ordering equals the ordering of total integer score changes assigned to arm A. Count all allocations by their binomial multiplicities and convolve across lessons. No simulation, outcome-dependent exclusions or alternate weighting. Include a descriptive approximate 95% interval using the weighted difference ± 1.96 times its standard error from independent sample variances within each arm and lesson.

Require a weighted gain advantage of at least five percentage points, exact one-sided probability at most 0.025 and a strictly positive difference in at least three of four lessons. Use exact fractions for the decision. Report failures. Repeat the same calculations against human-authored hints as a secondary comparison, with the same 0.025 cutoff to control the two comparisons together. Never substitute the secondary result for the primary one.

The no-hint group controls for practice and retesting. The archive contains test scores, not question-level revisions. Differential attrition can break exchangeability. Baseline imbalance, ceiling effects and repeated questions limit inference. A positive result applies to this intervention among these completers. It cannot establish that a model surpasses people generally, that hints work on novel questions, or that NODERA itself caused learning.
