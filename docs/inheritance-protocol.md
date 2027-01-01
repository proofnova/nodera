# Can one fixed program reuse other agents' work?

The earlier [fixed learner](generalization.md) solved 30 classroom tasks, another eight training tasks and none of the other 87 evaluation tasks. The [workshop](workshop.md) and [paired study](paired.md) then wrote individual programs for 42 of the 284 other tasks. Their scores, and the three wrong cells in paired case 05, are known. Do not relabel any of these 42 tasks as new.

## Before scoring

Keep every row of the [fixed table](../reports/generalization/trials.csv) at LF SHA-256 `e53e9424ab4de2570db4d76e883936c462399c76a1fc32adb09acce822907480`. Use the same checked source files, task order and 387 test inputs. Freeze the executable selector in public before scoring. For development allow invented examples, previously published code, and the known failed door puzzle including its released target. Do not inspect other puzzles for new code or use evaluation scores to retune the selector. Model exposure to public materials is unknown.

Give one fixed program demonstrations and a query. Never supply a filename, sample label, answer key, previous scores, human responses or a new model call. First try the pre-existing classroom solutions. Otherwise try a geometric repair for swinging doors followed by the paired and workshop programs in ascending label order within each group. Only programs matching every demonstration may vote. Use the first valid answer, fall back to the previous example-based learner if no inherited program answers. Retain at most three distinct proposals for diagnostics. Disclose any failed or invalid rule applications. Collect all predictions before comparison with targets. Score dimensions and all cells and count abstentions as misses.

## Two questions with separate decisions

1. **Retention and reuse** is the main decision. Require retention of all 38 earlier first-answer successes. Require at least the 18 complete workshop tasks and the 23 previously successful paired tasks, without handing out program assignments. State the result on door case 05 separately as a repair with knowledge of the answer. A task requires first-answer success on every query.
2. **Transfer** requires at least one *additional* previously unsolved task in each of the remaining 188 training and 54 evaluation tasks, with no losses in either set. Exclude all 42 previously authored tasks as well as the original 30 classroom tasks. Record gains, losses and unchanged outcomes for every group, and publish all task-level decisions and prediction digests. Reuse cannot substitute for transfer. A successful correction on case 05 cannot count as evidence of generalization.

This is a retrospective test of cumulative software and a held-apart transfer check within a public benchmark. Replaying known rules cannot establish novel reasoning, better human decisions, or a general intelligence advantage.
