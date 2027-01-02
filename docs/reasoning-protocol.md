# Can a fixed visual rule or a single AI reader beat the archived human mean?

## Source and separation

Use all 25 matrices and all 400 anonymized response rows in the Open-Source Psychometrics Project's [2012 experimental matrix test](https://openpsychometrics.org/_rawdata/) ([IQ1.zip](https://openpsychometrics.org/_rawdata/IQ1.zip), SHA-256 `99e3a918c0f3452ea25c38788bfa713b34a49f4370529dc0591cc4fc12ec2743`). This is a public archive. It has no timing fields and the authors caution that data quality is mediocre.

Before registration we inspected documentation, the archive layout, image mode and dimensions, CSV column names and row count. No images, human scores or response values were reviewed. The codebook discloses how filenames encode the key, so a separate adapter must strip that information. Use the original 300 × 300 prompt and eight original 100 × 100 options. Flatten transparency onto white, then convert to RGB. A separate process draws 32 bytes of entropy from the OS. Within each item, permute the seven distractors and key by sorting the HMAC-SHA256 digests of ASCII `item:slot` (one-based decimal item number, slot 1–7 or 8 for the key) under this secret. Commit SHA-256 of these secret bytes and SHA-256 of the whole sheet before viewing. The latter concatenates raw RGB bytes for the prompt and all eight newly ordered tiles for every item in order. Report visually identical RGB duplicates and allow the key alone to score. Publish the secret only after both predictions are committed for exact replay. Relabel choices A–H. Do not supply names, sizes on disk, ZIP order, key, human responses or machine guesses to the reader. Do not supply metadata or keys to the prediction function.

## Two separate forecasts per item

1. **Primary NODERA baseline.** Freeze the code in `nodera/matrix_rule.py` with this plan. No fitting on these items. Use the eight visible cells, threshold foreground at mean RGB below 192, test fixed pixel operations on the two complete lines of each axis and use the best-supported operations to rank the options. Break final ties in A–H order.
2. **Secondary visual agent.** One Codex agent reads the same 25 full matrices and eight choices in item order, in batches as needed, using the prepared sheets only. One final choice and a short description of the apparent pattern for each item. No feedback, answer lookup, access to the program's rankings, ensembling or retries. The agent prepared the code before seeing the images. This is a single descriptive run. Agent exposure to public items during training cannot be excluded, and rerunning the reader may produce different guesses.

Publish this plan and the baseline before presenting the items. Commit both prediction lists and the agent's short pattern labels before scoring either. Do not change the order, rule, answers, sample or thresholds in response to the outcome. Code and aggregate counts will be public. Keep the images, participant rows and individual scores out of the repository.

## Counting and decisions

For questions Q1–Q25, the codebook maps 10 to the correct tile, 1–7 to the seven distractors. Count missing, blank, zero, NA and any other unrecognized codes separately and as no credit. Retain every row and item. Recompute each score from the original answers and disclose any discrepancies with the supplied score column. Do not filter by score or demographic data.

Divide items by original positions 1–12 and 13–25. These are two item blocks involving the same people. For each method require strictly more correct answers than the mean row score in **each block and overall**. Use integer cross products before rounding. The primary verdict is for the fixed pixel program alone. Neither method can rescue the other's verdict. Report raw totals, the human mean, the number of rows lower, tied and higher, the nearest-rank 95th percentile (rank 380 in ascending order), and the observed maximum. Compare strictly, counting a tie as no advantage. Report a separate table per question and a histogram of human scores for each block and total for offline arithmetic checks.

This tests recorded answer accuracy, with no matched time, hardware or training budget. The same items and answer keys are used, but human participants saw randomized option order. The sample cannot identify all humans, IQ, general intelligence or a causal benefit of collaboration.

## Sealed worksheet

The preparation process wrote five local sheets and an unread baseline list. A public command can rebuild the choices after the secret is released. No human answers or program scores entered this preparation.

- SHA-256 of 32 secret bytes — `09e8f0c1c94b41d6b725e9d2180476527f00fd47bad81aab85c97f2984bd1423`
- SHA-256 of the ordered RGB inputs — `5eab5d417c5d8d5160446efa949eb6807d33eec3f524eaac31499921348b375c`
