# Can a frozen library learn from unfamiliar grid demonstrations?

This is a prospective comparison on a new public corpus, followed by a separate repeat on older questions. We know the earlier results. Before registration we checked source metadata, row counts, shapes and prompt overlap. No solver has been scored here on ConceptARC. Public exposure during model training is unknown. This is not a comparison with people.

## New corpus and guard against overlap

Use all 160 main tasks from Moskvichev, Odouard and Mitchell, [The ConceptARC Benchmark](https://arxiv.org/abs/2305.07141), [repository snapshot](https://github.com/victorvikram/ConceptARC/tree/0e67da6af879e4bad3d7cd3c196e8d551b445725/corpus). The attention checks in `MinimalTasks` are outside the study. There are 16 groups of ten. Each task has three test inputs, 480 in total. The manifest SHA-256 is `450550a4c18782eb14c466b2a005756739ca721b986315fe4050ed9a9f21babf`. Each line is the raw file SHA-256, two spaces, the POSIX path relative to `corpus` and LF, sorted by path.

Compare the sorted multiset of demonstration pairs and the sorted multiset of test inputs with all 800 ARC-AGI-1 and 1,120 ARC-AGI-2 files from the [pinned sources](unseen-protocol.md). Stop on any exact overlap, duplicate prompt, missing task, unexpected count or manifest mismatch. Similar ideas can still occur. One task has five demonstrations in this snapshot. Keep all of them.

## Method and decision

Freeze the implementation on main before scoring. Give the program ordered demonstrations and query grids only. Do not pass filenames, group, test targets, prior answers, scores, participant records or model access to it. Do not share learned state between tasks. Preserve the ordered [inherited proposals](inheritance.md). When the library abstains, try new structural reasoning, then the existing [spatial search](synthesis.md). Publish the implementation of any new rules first. Do not import the solutions of the 54-question follow-up or the feedback-based repairs. Keep the first three distinct outputs at most. Collect predictions for all cohorts before comparing with test targets. No tuning on these outcomes.

A task requires the first answer to match every cell on **all** its queries. Count abstentions as misses. Report whole tasks and individual inputs, old and new counts, gains, losses, coverage, rule attribution and prediction digests. Require zero lost first answers. On the 160 new tasks, require at least three **additional** complete solutions spread across at least two of the 16 groups. Report the contribution of the new structural search separately. This tests whether there is any repeatable gain on distinct problem groups. It cannot establish general intelligence or reliable new-domain performance.

## Previously evaluated questions

Repeat on the 314 [inherited rows](../reports/inheritance/trials.csv) at LF SHA-256 `55641becc68a52ec2dca2d4c9b254efb8a680c32e2380b80c1ef9bf116dc4857` and require the earlier prediction digests and ranks to match. Preserve all 79 earlier complete solves. Score separately the 188 other training tasks and the 54 other evaluation tasks. Keep the original additional-transfer bar of one new complete solution on **each** split and no regressions. The latter 54 were subsequently solved by task-specific programmers. They are no longer fresh tasks. This secondary decision cannot rescue a failed primary decision or revise the historical result.

Publish both decisions and per-task records even if neither succeeds. Preserve the exact source revisions, including the program commit. No benchmark grids or human records are needed to check the published counts.
