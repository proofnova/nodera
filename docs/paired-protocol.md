# What changes when the author can inspect the test question?

On the first random sample of 18, [authors who saw the test inputs](workshop-protocol.md) solved all 18. In a different sample of 24, [authors with demonstrations only](blindfold-protocol.md) solved 14. The two samples differ. A comparison of those two percentages does not tell us whether seeing a new question helps the author. We know both scores and the matched human bounds. This is a planned follow-up using the same 24 tasks, including every previous success and failure. It cannot change either registered outcome.

## One new pass on the exact same tasks

Reproduce the 24-task draw, numbering and three eight-task packets from the previous trial. Add an ordered array of unlabeled test inputs to each demonstration set. Keep every task, with no substitutions or retries. Use three fresh AI conversations with no history. Give each only its own eight cases. Withhold filenames, prior functions, tests, scores, earlier failure types, archive data, other authors' work and all official test outputs. Require a pure, bounded single-grid function for each case. Allow private experimentation on the packet or invented data. No stored input or answer grids, special-case examples, external resources, task names in logic or dynamic code execution.

Publish the functions before generating predictions. Check only safety, format and the interface before release. Run the exact same example gate, query scoring and all-input success criterion as the demonstration-only trial. Run all queries before comparing to any test outputs. Publish all outcomes with prediction digests. Verify the earlier table at LF SHA-256 `538222fade0519ae7215f59d2d738df673af93e7c59fbfea28ed6b6bdf9eff0d`, prior correct tasks and the common human denominators.

## Decision

Apply **all three** original [thresholds](blindfold-protocol.md) to this condition. Require at least 12/24 completely solved, a strict advantage over the archival human upper bound with all visits, and the same advantage on at least 20 complete tasks after dropping visits with no submissions. Use the same equal weighting, the same records and the same missing-data rules.

Also require a net gain of at least **three completely solved tasks** over the earlier 14. Report new wins, losses, ties, and the number and identity of tasks that changed status. Both the human comparison and the net-gain criterion must pass. Preserve the new result even if it is worse.

This is a paired comparison of two sets of generated programs, with different authors and the same public tasks. There is no random assignment of the information condition to authors, no controlled time or compute budget and no guarantee against model familiarity with the corpus. Any gain is descriptive. This is not an independent new task sample, a causal estimate or a finding of general human-level or superhuman intelligence.
