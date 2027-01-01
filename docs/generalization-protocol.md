# Can a fixed program solve any of the 284 tasks beyond the classroom?

The [second teaching trial](revision.md) kept the 30 selected successes but had no complete answers on its 284 other tasks. We know these earlier results. This is a follow-up on public data with known prior failures. It cannot establish novelty with respect to model pretraining.

## Population and separation

Use every row of the [previous table](../reports/revision/trials.csv) at LF SHA-256 `d647acff9c78eb4fc49a5b72c2348ef20fa494200886429ef0d82cf599385403`. Keep the original pinned [source manifests and overlap filters](unseen-protocol.md). Score the 197 other training tasks and the 87 other evaluation tasks separately. Also check all 30 previously solved tasks for regressions. They cannot count as gains.

Before evaluation, publish all new learner implementations and their selection logic. Develop them without inspecting the 284 puzzles or running development probes on them. Use invented examples for programming and safety tests. The three specialist authors have fresh contexts, without inherited demonstrations or access to corpora. The coordinator has access to the earlier experiment descriptions and code. This is a shared environment, not a technical guarantee of secrecy.

## Test a library that can fit rules from examples

For each query give the selector **only** demonstration pairs and that query grid. No filename, human record, cohort, task label, answer key or feedback. Retain the revised classroom's first candidate whenever it has one. Otherwise use a fixed collection of learners for panels, motifs, objects and individual cells. Each learns from the current demonstrations, without modifying its source or sharing state between tasks. Favor agreement on identical grids across distinct learners, then the smallest proposal index and finally panel, motif, object and cell order. Count at most one vote per learner per grid. Keep at most three distinct grids. Publish the voting logic before inference.

An answer requires exact shape and every cell. A task succeeds only if the **first answer on every query** is correct. Blank, invalid, exception and abstention outcomes never earn credit. Also report how often the correct answer was among the first three on every query and how many tasks had an answer on every input. Collect all 387 predictions before reading targets for scoring. Retain the first-answer and top-three results from the old table, verify its original prediction digests and publish a row per task with candidate digests. No post-score tuning.

**Primary decision.** Require at least one whole first-answer solution among the 197 and at least one among the 87, with all previous 30 retained. This is the same minimal other-task threshold as before with an added retention check. Report failures and the contribution of each learner separately. It is a low bar for evidence of any success and cannot establish broad reliability, a human comparison or the causal effect of collaboration.

A [separate study](workshop-protocol.md) draws a small sample to measure what happens when an agent actually writes new code per task. Even if that succeeds it cannot change this result.
