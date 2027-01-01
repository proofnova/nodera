# Can AI authors solve the *entire* remaining evaluation set?

The [fixed inherited program](inheritance-protocol.md) solved none of the remaining 54 public evaluation tasks. The earlier [workshop](workshop.md) and [paired trial](paired.md) accounted for all other 33 non-classroom evaluation tasks. Both encouraged testing new code per question. The new run covers all remaining 54 with no selection by difficulty or availability of human records. Leave all previous results unchanged.

## Assignment and information

Use exactly the evaluation rows with group `other` in [the inheritance table](../reports/inheritance/trials.csv) at LF SHA-256 `55641becc68a52ec2dca2d4c9b254efb8a680c32e2380b80c1ef9bf116dc4857`. Keep the verified task order. Assign numbers 01 through 54 and split them round-robin across three fresh AI contexts. Each gets only 18 anonymized sets of example pairs and their test inputs. No official test answers, filenames, human responses, existing solutions, prior scores or other authors' work. No browsing or external retrieval. Instructions separate roles within a shared workspace. Model pretraining may include public tasks.

Each author may write and check a single pure bounded function per case using examples and invented grids. No answer tables, storing example grids, input identifiers, dynamic code or I/O within rules. Allow abstention. Inspect format, termination and interface only before publishing. Freeze all programs before collecting the predictions. No substitutions or post-score fixes. Apply the [same scoring gate](paired-protocol.md). If any demonstration fails, score every test input of that task wrong. Otherwise allow one answer per query. Materialize **all** predictions before grading. Require exact shape and every cell for a hit. Report every failure, exception and abstention.

## Single decision with three requirements

1. At least **27 of 54** completely correct tasks including every query. Report task counts separately from the input-level results.
2. Exceed the [human upper bound](bounds-protocol.md) for the **same inputs** using all archived visits on tasks with complete coverage. Expect 50 fully matched tasks. Keep all 54 in requirement 1 irrespective of coverage.
3. Also exceed the human upper bound after dropping visits with no submissions, with at least 45 complete matched tasks in this comparison.

For both comparisons give inputs equal weight inside each task and tasks equal weight. Publish the mean first-prediction accuracy, human bounds, coverage, counts above/tied/below and prediction digests. Use the frozen [aggregate input table](../reports/bounds/trials.csv) at SHA-256 `acf3b380cc09e7e9c9665f9bc24c251c3b8232899d62504702cc12b301b5dfeb`. No recorded visit is not a failure.

This is a complete follow-up on one public remainder, with a per-task programming budget and known earlier failures. The scores cannot revise the earlier fixed algorithm, isolate the effect of cooperation or establish broad human superiority. Do not pool these scores with successes using known answers or call the result a private test.
