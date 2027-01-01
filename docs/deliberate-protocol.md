# Does checking an existing answer against other rules help?

The [first ConceptARC trial](../reports/concepts/summary.json) kept every earlier answer. It solved 32/160 whole tasks both before and after the extension. Of 480 inputs the earlier library answered 405, correctly on 184. This motivates testing a selector that can disagree. We already know those results. Two different, previously unscored public corpora are the primary test. The first trial remains in the record.

## Populations fixed before inference

| Source | Files | Manifest SHA-256 |
| --- | ---: | --- |
| [1D-ARC](https://github.com/khalil-research/1D-ARC/tree/1e74dc4cb4c58d8160e1fbd0ba638eb745f37147/dataset) · [paper](https://arxiv.org/abs/2305.18354) | 901 | `b641e1c47ffeb93775a0eb895b7040b7be0f8238f2e7ca4bdc6bb48b851c8c67` |
| [Mini-ARC](https://github.com/ksb21ST/Mini-ARC/tree/792d082c40d496f2f106f63fa7125bb115c8230b/data/MiniARC) · [paper](https://openreview.net/forum?id=F4RNpByoqP) | 149 | `7a79c840fa6953e259a4206057d64120caf69cb5c2230be99ca7f853c1e1f93f` |

Use the complete JSON directories in the pinned snapshots, regardless of counts quoted elsewhere. No traces. Use the [same raw manifest method](concepts-protocol.md). Before registration we checked repository descriptions, filenames, dimensions, syntax, counts and exact prompt overlap. All 1,050 problems have one query. Exclude none. Verify uniqueness and no identical prompts in the 1,920 earlier ARC files and 160 ConceptARC tasks. This test is new to the project. Pretraining overlap, shared ideas and correlated items are possible.

The earlier learner accepts grids up to 30 per side. The primary comparison uses all 615 compatible linear tasks and all 149 square tasks. Determine compatibility only from demonstrations and query inputs. Report separately all 286 longer single-row tasks of up to 128 columns, on which only the new line program runs. Never count a missing baseline there as a win.

## Controlled comparison

Freeze the implementation before scoring. Give each method only the examples and query. No name, group, answer key, previous results or cross-task state. Generate all predictions before grading. One complete first answer per task. Wrong, invalid or missing answers are misses. Do not search again after seeing scores.

1. **Previous** uses the frozen [structural and movement search](https://github.com/proofnova/nodera/tree/23f2f0d84820aac896c052a8130bc48c2d3f034a/nodera) with the inherited answer first.
2. **Fallback** keeps that answer when available and asks a new line learner only on abstention. The learner fits a shared transformation across rows or columns. It is developed using invented tests without seeing these datasets.
3. **Review** runs the same mechanisms even where the baseline answered. Compare independently proposed grids, breaking ties by a single frozen priority order. Distinct programs need not be statistically independent. Keep the first answer. No use of test labels for tie-breaking.

The primary decision compares **review with fallback**, isolating the effect of considering alternatives when an answer exists. Require strictly more correct first answers on each compatible corpus. Report gains and losses separately, the number of changed proposals, all three scores, abstentions and how often a correction costs an earlier correct answer elsewhere. Show differences from the previous library too. No pooled rescue. This is a descriptive threshold on two fixed corpora, not a population test.

Separately, rerun all three methods on the 160 earlier ConceptARC tasks. Match the previous ranks on all 480 inputs. Require all three answers right for a whole solution. Test the earlier aim of three or more net additional whole tasks, gains in two or more groups and no lost first answers. A successful repeat cannot change the primary decision. No claims about people, general superiority or independent replication on those same tasks.
