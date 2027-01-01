# When did real human–AI teams outperform both baselines?

This is a **retrospective reanalysis** of Bansal et al.'s [randomized study](https://arxiv.org/abs/2006.14779) and their [public decisions](https://github.com/uw-hai/Complementary-Performance/tree/6cebab4ffd2b332ebec5e27e7632e7bf1c36ba5f/experiment-data). The original research is published. We examined the design, column definitions, coverage and duplicates before locking this plan. We do not claim independent confirmation with new people. These people never used NODERA. This cannot substitute for the [separate review pilot](live-protocol.md).

## Fixed samples and comparisons

| CSV in `experiment-data` | SHA-256 | Rows | Unique assignment IDs |
| --- | --- | ---: | ---: |
| `decision-result-filter.csv` | `0cc48875d451e095db8307e7b2cf616d5ad2277e200c8d2579e07db174c1f9f0` | 66,040 | 1,621 |
| `decision-result-prefilter.csv` | `1074a05e0a4f113a1f8b8bfe8a887f455ad57dec5a4838fbe5357c85e3e84af6` | 68,810 | 1,689 |

Use the authors' filtered file as primary. Compute each of `amzbook` (50 items), `beer` (50) and `lsat` (20) separately. Compare `Human` with `Conf.`, in which participants saw a prediction and confidence. Use `choice == y` for the decision and `pred == y` for the model. Check that every question has the same target and prediction across observations and each assignment has one condition. No text, surveys, model training or participant-level exports. For context, show the other assistance conditions separately with no selection by observed performance.

Four IDs in the beer task each have two responses on every item. Do not assume the rows are identical or different people. Average correctness within each assignment ID and question, then average over IDs in that arm and over questions, equally weighted. Check all assignments have every question and exactly the expected multiplicity. Compute rates as exact fractions before rounding. Each assignment gets the same weight even if repeated. The model has one fixed prediction per question.

**Primary decision.** On every task family, require the observed mean decision accuracy in `Conf.` to be strictly greater than both the unaided human mean and the model alone. Also report the separate test against the unaided mean in all families. No pooled rescue and no substituting a different explanation condition. This is a descriptive threshold on the chosen samples. It does not test superiority to each person.

For each family, report the mean gain of the team over each baseline. Decompose the team-minus-model gap into the fraction of all decisions correct on model errors and the fraction incorrect on model successes. These are different groups of people, so do not call these corrections to an individual's earlier answer. Repeat the decision after excluding the four duplicate IDs and on the full prefilter file. These checks do not replace the primary result.

Report assignment-level sampling uncertainty with a deterministic percentile bootstrap (4,000 draws). Resample complete assignment mean scores with replacement separately in the two arms, keeping the item set and model fixed. Use `random.Random(14000 + index)` for alphabetical task index starting at 0, draw Human then Conf. on each iteration with `randrange`, and take sorted indices 99 and 3899 (zero-based) for each difference. Report these intervals only for the primary file. They do not quantify generalization to other items and do not control multiple comparisons.

Publish only an aggregate JSON report, anonymous task-by-condition counts and the replay code. Preserve mixed or negative findings. Do not pool these results with any NODERA response files.
