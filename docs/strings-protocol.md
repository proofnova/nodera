# Can example-based learning solve external text tasks without a program per file?

NODERA has previously fitted grid transformations. Add a domain-specific grammar for text and compare single operations with composition. The system must learn from examples per request. This is an engineering test of adapting the method to a new domain. It does not test zero-shot transfer of grid rules, replace a competition score or establish general intelligence.

## Source and folds

Use the [SyGuS-Comp 2019 PBE SLIA track, Euphony directory](https://github.com/SyGuS-Org/benchmarks/tree/13c8deb68a873635879c9a69bc78caebd340f646/comp/2019/PBE_SLIA_Track/euphony). SHA-256 of the ASCII manifest is `b24c971e68da2dbee603076b9752caf4381b4a6f2fffaf1523e193c0757af848`. Each line contains the file SHA-256, two spaces, the original base filename and LF, in ascending filename order. We checked filenames, types, syntax, duplicate counts and sizes before fixing the plan. The authors may know common spreadsheet techniques. These are public benchmarks.

Read the 362 literal equality examples in all 100 files without executing any expressions. Check the original manifest, exact types, task counts and all examples. Remove the one identical within-task duplicate before splitting. Fail on conflicting outputs or a duplicated task. In each of 361 folds withhold one distinct input and output, use every other pair from that file as demonstrations and predict for the held input. Never share state across files or folds. Do not pass filenames, grammar declarations, solution text, the target value or any other task metadata to the predictor. Collect all predictions before comparison. No row or literal from the source files will be republished.

## Fixed comparison

Publish the grammar, search budget, ordering and both modes on main before computing outcomes. Use the same elementary copying, token, text, formatting, counting, arithmetic and predicate operations in both modes. An elementary answer must match every demonstration. Retain its first proposal whenever present. Only on abstention try combining fragments, learned replacements or further transformations into a new program. Every accepted program must reproduce all examples exactly. Never use executable input or external calls. No manual code per task, corrections, tuning on results or second guesses.

A correct prediction requires identical type and value. Treat no output as a miss. A file succeeds only when every held-out input is correct on the first proposal. Report full-file successes and row counts for both methods and abstentions. Report results separately for the 79 files with at least three distinct pairs and 21 files with only two. A one-example rule can be ambiguous. Do not claim the 361 folds are independent.

**Primary decision.** On the 79 files with at least two demonstrations per fold require at least 20 fully solved tasks, including at least three additional whole tasks compared with the elementary mode, and no lost correct predictions. Publish both outcomes even if that bar is missed. Report a digested record per task, without inputs, targets, predicted text or inferred literals. This study measures reconstruction of the finite examples, not the intent of the original spreadsheet authors.
