# Can an AI infer a rule before seeing any test input?

The [workshop](workshop-protocol.md) solved 18/18 tasks when three AI authors could see test inputs as well as demonstrations. On the nine matched evaluation tasks that was above the upper bound derived from the [archived human attempts](bounds-protocol.md). Those observations motivated this follow-up. Freeze the following design before drawing a disjoint sample. No code or answer from those first 18 tasks can be reused by the new authors.

## Sampling frame and information available

Use the 87 other public evaluation tasks in the [fixed test](generalization-protocol.md). Keep only those with at least one archived human visit for every query. Remove all nine evaluation tasks in the workshop. This leaves exactly 74 eligible tasks. The fixed program's evaluation result is already known. The data are public and may be familiar from model training.

Sort the 74 by the SHA-256 of the ASCII string `commit/filename`, then by filename. Here `commit` is the full lowercase public commit first containing this protocol and `filename` includes `.json`. No newline. Select the first 24. Number them 01 through 24 and assign them round-robin to three new AI contexts. No replacements, early stopping, changes after scoring or retries for low results.

Each author receives only its eight numbered collections of demonstration pairs. Withhold **all test inputs**, official answers, filenames, archival counts and other code. The author infers one general single-grid function per lesson. Allow invented examples and testing against its own demonstrations. Disallow example lookup, case identifiers, stored answer grids, network, I/O or dynamic evaluation inside functions. No exchange between authors. Restrict review to contract, format, safety and bounded execution. Freeze all functions publicly together before running them against real queries. Roles share a workspace and use instructions for separation. This is not a secure enclave or an official competition run.

## Decision fixed in advance

Use the assigned rule only. If any demonstration is wrong, missing or invalid, count zero on every query for that task. Otherwise take its sole answer per query. Collect all predictions before scoring and compare every cell and both dimensions. Count all abstentions and exceptions as misses. Publish outcomes and prediction digests for every task.

1. Require at least **12/24 tasks** completely correct on every input.
2. Require the average first-prediction hit rate to **exceed the human upper bound** on the same sample. Use the exact method of the [bounds protocol](bounds-protocol.md) with all visits. Average inputs equally within each task and then the 24 task means equally. The upper bound credits every visit with any correct submission, even after failed attempts. This compares the program with the mean of archived attempts, never the best individual.
3. Require the same strict advantage after dropping visits with no submissions and recomputing complete task coverage. Require at least 20 complete tasks for this sensitivity check. Compare both sides on that same subset.

All three conditions are necessary for the primary decision. Report the two differences, the sample denominator, and how many tasks were above, tied or below the upper bound individually. For context compute the one-sided 95% lower confidence limit for the number of the 74 tasks above the all-visits upper bound under uniform sampling without replacement. Use the smallest integer total K for which the upper tail of Hypergeometric(74, K, 24) at the observed count is at least 0.05. This model treats per-task outcomes as fixed, assuming the hash ordering behaves like a random draw. Different author assignments or prompts could change outcomes. The bound describes sampling only, not model variability or human population performance.

This is a comparison of new agent-written programs on a sample of known difficult tasks, with unknown prior exposure and different resources. It cannot rescue a failed criterion on the full fixed library, establish performance across all domains or substitute for a test with people using NODERA.
