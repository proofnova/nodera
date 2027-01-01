# What can the human attempt counts actually tell us?

This is a secondary comparison using the [ARC Prize human testing data](https://huggingface.co/datasets/arcprize/arc_agi_2_human_testing/tree/83ef59f157465abdc6f858233ec796bdc485f676) and the two [fixed](generalization-protocol.md) and [adaptive](workshop-protocol.md) experiments. This plan was written after the fixed program had run and before inspecting its grades or calculating the comparisons. The data card, some preview rows, row counts, key uniqueness and task overlap were visible when planning. The archive was collected outside NODERA. It supplies no observations for the [live pilot](live-protocol.md).

## Keep every comparable input

Use the 4,681 rows of `test_pair_attempts.csv` at SHA-256 `d13f1a05580285a04f6bba4dafefdc4fd81a45014c134f6625d1ab625d7deea5`. Require the combination of task set, task ID, test index and session ID to be unique. A session need not be a unique person. Match each of the previous 284 other tasks by public split, name without extension and zero-based test index. Count a task only if there is at least one recorded attempt for **every** one of its inputs. Record the missing and partial task counts separately. Do not invent missing decisions or treat them as zero. Check the task counts against the pre-match of 72/197 training tasks and 83/87 evaluation tasks.

## Bound what is unknown

A record reports the number of submissions `n` and the number correct `c`, without order. Require integers with `0 ≤ c ≤ n`. Assign zero to both bounds for a recorded visit with no submission. If all submissions were correct and at least one was made, the first must have been correct. If none were correct, the first could not be correct. Any mixed record contributes zero to the lower bound and one to the upper bound. The upper bound is also the fraction of recorded attempts with any success. No independence assumptions or significance tests. These are bounds from missing order, not confidence intervals.

Within an input, average both indicators over all its records, including zero submissions. Compare with a binary first-prediction hit from the fixed program for that exact input, counting abstention as zero. For each task take an equal mean across inputs, then average tasks equally within each split. Use exact fractions. This measure is **per input**. It is different from requiring every prediction in a task to be right. Never reconstruct a person's full-task score from different sessions.

**Primary decision.** Require the fixed program's first prediction mean to exceed the human upper bound separately in both matched splits. If it is below the lower bound, report that direction. Otherwise report an unresolved comparison, including equality. Also report a sensitivity check dropping zero-submission attempts and recomputing coverage before aggregation. No pooling or replacing the primary analysis.

Repeat descriptively for the preselected eighteen adaptive tasks. There are nine fully matched evaluation tasks and **no fully matched training tasks** in this sample. Keep any missing comparison null. Score only the corresponding query after the demonstration gate. Publish grouped counts by input and aggregate exact values, with no session identifiers, timings or raw responses.

These groups differ in time, computational resources and prior exposure. Success on a subset cannot establish broad intellectual superiority or a benefit to people receiving assistance.
