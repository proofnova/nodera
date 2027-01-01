# Can the four repair rules solve newly generated grids?

Freeze this document, `tools/novel_grids.py` and its synthetic tests in one public commit before constructing the scored set or running the solver on it. The comparison uses the [previously frozen program](https://github.com/proofnova/nodera/tree/26e352f729fde974e7c7ea9fd1a66bfd13f1d0b8) without updates. This evaluates transfer **within four specified rule families**. It does not evaluate discovery of unknown families, performance against people, or general intelligence.

## Separation of generation and scoring

The generator author worked in a fresh context with the four requested rule descriptions and the [public account of the earlier experiment](synthesis.md). That author did not receive the solver implementation, its unit tests, earlier puzzle grids or their solutions. The protocol and scoring author had previously inspected the solver. The high-level rules are deliberately shared, so this separation concerns implementation and instance construction. It does not make this an externally blinded benchmark.

Before freezing, use only small hand examples and generator contract tests. No candidate is selected by running a solver, scoring an answer or consulting the earlier puzzles. No generation from original task files, no picture rotations or palette changes of a previously released puzzle, no human response data.

## Reproducible sample

Use the first 16 lowercase hexadecimal characters of the public freeze commit as the 64-bit master seed. For each family in the order below and each decimal number 1 through 100, hash the ASCII string `{seed:016x}/{family}/{number}` using SHA-256. Interpret all digest bytes as an unsigned big-endian integer to seed a local Python `random.Random`. The committed generator defines the draws. Use the first published freeze, without seed shopping, retries for performance, post-score exclusions or replacement tasks.

Generate **400 tasks**. Each has three labeled demonstrations and two distinct test inputs from the same construction and task-specific parameters. Draw fresh cell arrangements, locations and dimensions, with digits 0–9 for colors including background. Draw the five input shapes without replacement within a task. All grids fit within 30 × 30. The generator computes the two target grids directly. The four constructions are deliberately narrower than many possible readings of the original descriptions.

1. **`shadow`**. Use input dimensions of 3–7 cells per axis and repetition factors of 2–4 per axis. Move the foreground mask one cell along a chosen diagonal with wraparound. Leave the original marks intact, add a distinct shadow only on background cells, then repeat the resulting tile vertically and horizontally.
2. **`border`**. Use motifs of 2–4 cells per axis with at least two occupied rim cells. Enlarge the original motif into a central array of solid blocks with a one-tile margin. For each occupied outer cell, stamp the original motif in the adjacent margin for every outward edge. A filled corner therefore produces two stamps.
3. **`overlap`**. Use dimensions of 5–13 cells per axis. Reflect the foreground across the horizontal or vertical axis, or rotate it half a turn. Use distinct colors for the original foreground cells that overlap and those that do not. Keep the background intact.
4. **`detour`**. Use 9–17 lanes and a path length of 12–24 cells. A line starts on one side and encounters multiple separated one-cell obstacles. Split around each obstacle on both neighboring lanes and return immediately after it. Provide enough clear space for both branches. This checks an isolated-obstacle case and omits interacting obstacles and dead ends.

## Scoring and failure handling

For each query call `synthesis.compare(demos, query)` with the three demonstration pairs and that query alone. Withhold the task number, family, seed, other query, targets and all evaluation feedback. No state is learned between calls. Collect predictions before comparing them with the targets. Preserve the program's order, with at most three distinct rectangular predictions per input. Require exact dimensions and every digit. No partial credit or second try using feedback.

Allow 30 seconds of elapsed worker time per query, excluding queueing. A timeout, solver error or malformed response counts as a failure for that query. Keep abstentions and wrong grids in the denominator. Report all four failure categories separately. An invalid source digest, malformed generator output or interrupted run prevents publication of a complete result. Do not silently skip a case or select a new seed.

The **only primary criterion** is at least **90 out of 100 tasks in every family** with both test inputs correct on the first prediction of the extended solver. A task with only one correct first prediction fails. One family below 90 fails the overall criterion. Averaging or pooling across families cannot rescue a failure.

Also report baseline and extended scores at one and up to three guesses, always requiring both inputs. For attribution, count a task when the extended solver gets both first predictions right, the original solver fails on at least one input, and at least one newly correct first prediction uses that family's rule. Use `tiled_shadow`, `border_motifs`, or names beginning with `overlap_` and `detour_`, respectively. Separately count tasks where both correct first predictions use the corresponding family. These are descriptive checks of the selected rules and their ordering.

## Publication

Publish `reports/novel/summary.json` and `reports/novel/trials.csv` with the public commit, source and result checksums, exact task counts, per-family outcomes and per-task audit fields. Include digests for generated cases and ordered predictions so they can be independently regenerated without publishing target grids. Runtime measurements go in the accompanying report and are excluded from deterministic checksums. Preserve the entire comparison on failure. Treat any later change to the generator, policy, model or threshold as a separate study.
