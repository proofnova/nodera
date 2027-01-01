# Can protecting a strict majority reduce harm from overriding human answers?

This is a **post hoc design on two previously scored public datasets**. The [earlier comparison](partnership-protocol.md) showed that the original program displaced 28 correct person–task answers in the training split. These were 28 observations, potentially including repeated participants. The earlier group result and the [extended program’s results](synthesis-protocol.md) were also known. We register the following rule and tests before grading this replay. Neither split provides an independent confirmation.

## Fixed sources

Use the exact [ARC-AGI-1 tasks](https://github.com/fchollet/ARC-AGI/tree/399030444e0ab0cc8b4e199870fb20b863846f34/data) and [H-ARC responses](https://osf.io/download/9b4m6/) described in the [earlier protocol](partnership-protocol.md). Retain its source hashes, scoring by exact grid equality, ordering, sample checks, missing-slot handling and [experimental scope](https://doi.org/10.1038/s41597-025-05687-1).

| Split | Tasks | Observed participants | First responses |
| --- | ---: | ---: | ---: |
| Training | 400 | 783 | 4,736 |
| Evaluation | 400 | 946 | 4,101 |

A structural comparison before scoring found the same complete JSON task under two names, `training/40853293.json` and `evaluation/070dd51e.json`. Keep both 400-task primary analyses unchanged. As a separate sensitivity check, remove the named copy from each split, recompute both tests on each remaining set of 399 tasks and report the results without changing either primary decision.

Use every observed first attempt on the first test input, including responses from incomplete sessions. One vote per observed person–task pair. Later guesses, unfilled slots and other test inputs do not enter the scores. Never use an archived correctness flag as the answer key.

Use the original 0.11 and extended 0.12 programs with the four source digests in the [synthesis plan](synthesis-protocol.md). The [selection rule and decision gates](../nodera/council.py) have LF SHA-256 `7feb349ea6743c55722e6aa0e6ea458e0458899043ec3e4d84e08e324e5311ab`. Check against both published task tables, with LF SHA-256 `54e9caac57e4929c3f4ef482a55339a8acd75b2a3014d00fb148ac69f88502d5` for [partnership](../reports/partnership/trials.csv) and `a472c3b481d4b79b821189fa64e04714488ab176cdedb4d81feb795b0dbc3f15` for [synthesis](../reports/synthesis/trials.csv). Stop on any integrity or shared-outcome mismatch.

## Freeze every choice before scoring

Run each program on ordered demonstrations and the first query only. Keep its first proposal, or abstain if none exists. Use the most frequent identical human first grid as the group baseline. Break a tie by choosing the lexicographically smallest tuple of row tuples. Count agreement on the full grid including its dimensions. A strict majority means **more than half** of the observed voters submitted one identical grid.

| Extended program and human votes | Individual answer for each person | Group answer |
| --- | --- | --- |
| Program abstains | That person's own answer | Human plurality |
| Program answers and a strict majority agrees on one grid | That person's own answer, including dissenters | Majority grid |
| Program answers and no strict majority exists, including exactly half | Program's first grid | Program's first grid |

The selector receives only a proposed grid or abstention and the human first grids for that task. It has no task or participant identifiers, answer key, flags or later responses. Separately replay two unconditional overrides. Each uses its program whenever available and otherwise keeps the respective individual or plurality baseline. The **original 0.11 override** is the prespecified loss comparator. The 0.12 override isolates the effect of protecting a majority with the same extended program. Commit all decisions for both splits to memory before grading any.

## Two separate tests

Use exact fractions for decisions. Evaluate each 400-task split separately.

1. **Personal.** Average the correctness indicators within each task, then weight every task equally. The new rule must strictly improve on unaided individual responses and lose strictly fewer correct person–task answers than the original 0.11 override in each split.
2. **Plurality.** The new rule must solve at least one additional task net of losses compared with the unaided human plurality, with no more losses than the original 0.11 override in each split. Each group decision counts once per task.

A correction changes an incorrect baseline answer to correct. A loss changes a correct baseline answer to incorrect. Measure each against the same unaided baseline. Count individual losses as raw person–task pairs and group losses as tasks. Publish `personal_met` and `plurality_met` across both splits. The overall `criterion_met` requires both tests to pass. Never pool the splits to rescue a failed comparison.

Report each split and its first and last 200 tasks in ascending ASCII filename order. The halves are descriptive only. Include program coverage and hits, majority protection, overrides, corrections, losses, exact task-weighted individual rates and group counts. Publish aggregate JSON and task-level CSV only. Exclude participant identifiers, raw responses and grids. This replay uses other people's votes when deciding whether to retain an individual's answer. It cannot measure unaided individual reasoning, live collaboration, independent population effects or general superiority.
