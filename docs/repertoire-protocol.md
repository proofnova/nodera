# Can new rules recover any of the external misses?

This is a **development follow-up**. Our [original comparison](unseen-protocol.md) produced no complete first-attempt solves in either split of ARC-AGI-2 after removing overlaps. The [published rows](../reports/unseen/trials.csv), LF SHA-256 `5db1464654e2bf75f6d2fc307ecf346f8c649c9a4156acb9bd4a71b9f5965e42`, are the immutable comparator. That result stands regardless of this follow-up.

## What informed development

Group tasks by the shapes of their demonstrations. The first group preserves both dimensions throughout. The second consistently reduces area. The third contains the rest. Within each group, sort by the floor of the mean demonstration input area, then by filename. Reserve the smallest seven training tasks and four evaluation tasks per group for inspection. Treat all 33 as development material even if some are too difficult to interpret. Developers could inspect all demonstrations and query grids for these tasks in separate files stripped of test outputs. Prior aggregate misses were known, and the source benchmark is public. The other 314 tasks had metadata and previous results available, with no example grids supplied to the developers of these rules.

| Group | Training stems | Evaluation stems |
| --- | --- | --- |
| Same shape | 833966f4, 87ab05b8, b5bb5719, 5ad8a7c0, b7256dcd, e3fe1151, 9968a131 | 28a6681f, d35bdbdc, dbff022c, dd6b8c4b |
| Smaller area | a6953f00, 8abad3cf, 6d1d5c90, 79cce52d, 25c199f5, 337b420f, 5ecac7f7 | 20270e3b, b0039139, 291dc1e1, e8686506 |
| Other shapes | 8618d23e, cf5fd0ad, 973e499e, 8fff9e47, 3cd86f4f, e3f79277, 33067df9 | eee78d87, 78332cb0, f931b4a8, 269e22fb |

## Lock before scoring

Freeze [the selector](../nodera/repertoire.py) and [scene](../nodera/scene_rules.py), [expansion](../nodera/expansion_rules.py) and [reduction](../nodera/reduction_rules.py) rules at this plan's public commit. Use the same input and original solver hashes as the previous comparison. Run all 435 queries independently. Supply demonstrations and one query only, with no IDs, group labels, other queries or feedback. Retain all old proposals when present. On abstention try the three modules in that order, accept only rules that reproduce all demonstrations, and deduplicate up to three distinct outputs in proposal order. Complete every prediction before grading. Reject a mismatched prior transcript or changed source. Do not update rules or examples after scoring.

The primary **repair** decision requires at least one net additional task correct on the first answer among the inspected tasks in each split, with no regressions. Count only tasks with every test input exactly right. The separate **transfer** decision applies the same requirement exclusively to the remaining 212 training and 102 evaluation tasks. A repair cannot count towards transfer. Publish all four denominators, all misses, all-input coverage, first and up-to-three solves and per-task prediction hashes. Do not infer that the four previous ARC-AGI-1 rules transferred. They remain frozen. Neither outcome constitutes an official score or a test of general superiority.
