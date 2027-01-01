# Can a fixed rule match people on alphabet arithmetic?

A person sees an equation such as `A+3=D` and decides whether it is true. We will compare an explicit NODERA rule with the recorded answers of all 91 people who completed the same laboratory task. The primary question is whether the rule exceeds the **participant-weighted mean accuracy**. Beating the best recorded accuracy is a separate, stricter comparison. A tie never counts as a win.

This is a retrospective comparison on a public archive. We inspected the instructions, program, file layout, response codes and sample structure before fixing this plan. We have not scored the rule or calculated human performance. Freeze this document before scoring. Publish the result even if the rule ties or loses.

## Fixed source and population

Morey, R. D., Lu, J., and Rouder, J. N. (2020). [Alphabet Arithmetic, v1.0](https://doi.org/10.5281/zenodo.3935999). The [authors’ procedure and data dictionary](https://richarddmorey.github.io/alphabetArithmetic/) describe the University of Missouri experiment. Participants received the rule, judged each equation by keypress and received feedback. The archive omits noncompleters. Its [MIT license](https://github.com/richarddmorey/alphabetArithmetic/blob/44e5229/LICENSE) credits Richard Morey. Publish aggregate results only.

| Input | Frozen value |
| --- | --- |
| [Zenodo ZIP](https://zenodo.org/records/3935999/files/richarddmorey/alphabetArithmetic-v1.0.zip?download=1) | 1,406,315 bytes |
| ZIP SHA-256 | `dcde3b8280634aabdb190db9f50bb387b4e2e2136cbaa2088071af6d5b593d1e` |
| [Original task code](https://github.com/richarddmorey/alphabetArithmetic/blob/44e5229/task_code/AA4A.C) SHA-256 | `acb883e3ee2a87e88f5838e92f9440cc69d4c58223fb662cf90a5c1a35b1f74a` |

Read only the 91 individual files in the archive’s `data/` directory as observations. Each row has 13 space-separated fields and no header. Require 91 distinct participants, each with trials 0 through 309 in order, for 28,210 presentations. Every person saw the same 120 distinct equations in a randomized sequence. For each person 110 equations occurred once and ten occurred 20 times each. The ten include one true and one false equation per addend. Repetitions and order can differ between people. Check that stimulus identifiers, displayed operands, repeat flags and running occurrence numbers agree with this design. Exclude no participant and replace no trial.

## Keep answers separate from predictions

1. Reconstruct the five displayed characters using only the first letter position (1–8), digit (1–5) and proposed result position (1–14). Use English alphabetical order starting at A.
2. Give the solver that string alone. Starting at the first letter, advance one letter for each unit of the digit and compare the resulting letter with the displayed result. Return one true or false judgment. Use no participant or stimulus ID, answer key, response, history, feedback, timing, fitted parameters or external service.
3. Freeze those predictions before the scoring pass. Independently compute truth by integer addition on the original operand positions. Check it against the archived `tru` field and check each recorded correctness flag against the response and truth. Score the machine separately against the verified truth. An incorrect machine prediction counts as an error. A source mismatch, missing or duplicate row, missing field, `NA`, unknown response code or invalid archive stops the analysis.

## Four matched views

| View | Which presentations count on both sides |
| --- | --- |
| **All, primary** | All 310 per person. Count the recorded binary key even if timing was flagged. An invalid key (`rsp11`) is an incorrect answer. |
| First presentations | The first occurrence of each equation in that person's actual order, 120 per person. Include the first showing of equations selected for repetition. |
| Later presentations | Occurrences 2 through 20 of the ten repeated equations, 190 per person. |
| Timing and key sensitivity | Restrict both sides to the same rows with a binary response and a recorded time of at least 200 ms. This excludes negative times, which the authors flag as invalid, and responses that triggered the speed warning. Apply no upper cutoff. |

The first and later views use the primary response rule. Report the number of invalid keys, negative times, nonnegative times below 200 ms and distinct rows removed in the sensitivity view. Count overlap only once when removing rows. Stop if any view has no eligible rows for any participant. The three secondary views cannot replace the primary result.

## Decisions and limits

For each view compute machine and human accuracy separately for each person's identical sequence of eligible items. Give each person weight 1/91 even when row counts differ. Report the total rows and correct counts for each side, both mean accuracies and their difference in percentage points (machine minus human). Separately compare the machine mean with the highest recorded individual accuracy in that view. Classify each comparison as higher, tied or lower using exact fractions before rounding. Also count how many of the 91 matched comparisons the machine strictly wins, ties or loses and how many people reached the accuracy ceiling. Do not publish identifiers, demographics, individual records, rankings or individual score tables.

These are descriptive comparisons with the archived completers. Repeated judgments from a person and repeated equations are dependent. Make no population significance claim. A perfect human result leaves no room for a strict win over that result. The machine receives clean typed symbols and a hand-written rule that makes the calculation trivial. People had to see a display and operate a keyboard. This comparison cannot establish faster responses, rule discovery, broad reasoning ability or general superiority to people.
