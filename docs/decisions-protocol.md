# Can a fixed allocation program outperform people on the same 56 decisions?

This is a retrospective comparison with the [Franco et al. experiment](https://doi.org/10.1371/journal.pcbi.1012447), not a new human experiment. Before registration we checked the task design, fields, response vocabulary, counts, timing design, file identities and agreement of the input problems. No human accuracy, comparison or machine score has been computed for this study.

## Frozen sources

- [OpenNeuro ds005427 v1.1.1](https://doi.org/10.18112/openneuro.ds005427.v1.1.1), [commit cdbbdc26a401a3870ae37d14df878d36cab616d0](https://github.com/OpenNeuroDatasets/ds005427/tree/cdbbdc26a401a3870ae37d14df878d36cab616d0). Read only 140 behavioral event TSVs, numbered participants 01–20 and runs 01–07. Use the eight `response_screen` rows from each. The same problem appears in several event phases. Count it once per participant. Require all 20 × 56 trials with no duplicate or missing assignments.
- [Experiment input files](https://github.com/jpfranco123/KS-Decision-T2/tree/2fa3fda345efe59730bd4283961c220164c5583b/Assets/DATAinf/Input/KPInstances) at commit `2fa3fda345efe59730bd4283961c220164c5583b`, files `i1.txt` through `i56.txt`. The event tables concatenate the digits within each six-item vector. Recover the actual boundaries from these files. Match instance number, ID, both concatenated vectors, capacity and target on every trial. Use the study's low and high typical-case complexity labels, 28 problems each.
- Hash ASCII lines containing the relative path, one space, lowercase SHA-256 of the original file and a newline. Sort by path within each source. Paths start at `sub-01/` etc. for the TSVs and use the plain filenames for the inputs. The combined SHA-256 must be `ab0923b05dfabad586be568dc4886a3d001d29bb608aca985125581c643e9296` for the TSVs and `92c1d5c71b9cb9361787962b81e8c87db4bd653ca1d3781da18f1549193750b2` for the inputs.

## One decision, one attempt

In numerical order 1–56, pass only six weights, six values, the weight limit and the target value to a new Python process for each problem. Apply the standard capacity-indexed 0–1 knapsack table, one pass per item in descending capacity order. Return yes if the best feasible value reaches or exceeds the target. No retained state, tools, participant information, answer key, lookup by number, complexity label, retries or tuning. After all predictions, independently check the key against all 64 subsets on each six-item problem and reconcile responses with the archive's correctness field. Abort scoring on any input, key or coding inconsistency.

People previewed the items for 3 seconds, saw the constraints for 22 seconds and had 2 seconds to enter a choice. Use **22 seconds** per program decision from preparing the isolated input message through process startup, parsing, calculation and receipt of the answer, measured in integer nanoseconds with a monotonic clock. Exclude retrieving, validating and separating the source tables and later scoring. Count a late, missing or invalid program answer as wrong. A participant without a recorded yes or no is counted wrong. A missing trial is a data-integrity failure. Publish all measured times including failures. Timing is machine-specific. Replay the answers and verify the stored timing decisions separately.

## Criteria locked before scoring

For all 56 problems and separately for the low and high strata, count program hits, human hits out of 20 times the number of problems, each participant's total, the strongest individual total in that group, and itemwise majority hits. Give a tied vote full credit and report the tie count. A correct majority requires more yes than no on a yes item or the reverse on a no item.

**Primary** · Require a correct, on-time program answer for every problem and an accuracy advantage of at least five percentage points over the mean individual in **each** stratum and overall. Use integer comparisons before rounding. This is an operational threshold, not a significance test.

**Two separate secondary comparisons** · Require strictly more correct program answers than the highest individual score, and separately than the majority score including tied votes. Each secondary criterion requires a strict advantage in both strata and overall. An equal score fails that comparison. Do not replace the primary decision with either secondary one.

Publish only problem-level counts, choices, timing and aggregate results. No participant identifiers, individual answer histories or medical data. These are the same numerical inputs with different interfaces, physical conditions and resources. A program supplied with the method for six-item feasibility cannot establish general intelligence, better human learning or superiority over people outside this sample. The 1,120 trials share 56 problems and 20 participants.
