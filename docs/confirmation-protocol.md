# One fixed holdout for discovery speed

The [first relay study](relay-protocol.md) met seven of eight criteria and **failed overall**. In the second mixed cohort the relay beat the ledger on 19 seeds, tied on 39 and lost on 6 (two-sided exact sign p = 0.0146333, above 0.00625). The [256-seed record](../reports/relay/trials.csv) and its [summary](../reports/relay/summary.json) stand. The smaller number of informative, non-tied comparisons motivates a larger independent seed set. This protocol is written **after** seeing that first result and **before** scoring the holdout.

## What stays fixed

Use the [published implementation](../nodera/relay.py) with SHA-256 `47fdee278d11d60a8dc542e385849cb56c4fbc0de42cf5fd896abdec615bd877` (LF line endings). Run `simulate(family, seed, True)`. This omits the three exploratory switch controls to save resources. The three remaining arms use the same code, stream labels, first generation, four rounds, 12 generations, 4,608 trials per arm, examiner and 32-solution endpoint as the first study. There are no policy, task or scoring changes.

Run exactly 256 seeds per block, four times the first block size. With a non-tie rate near the observed 25/64 this would give roughly 100 non-ties per mixed block, though neither that rate nor the size of a possible benefit is assured. The block size will not depend on observed counts.

| Task | A | B |
| --- | --- | --- |
| Layered | 110001–110256 | 120001–120256 |
| Mixed | 130001–130256 | 140001–140256 |

## Decision

For each block independently compare the relay with the original method and the earlier coordinated ledger. Waiting time is zero for a first-generation hit and 12 for a miss. A saving is control wait minus relay wait. Report wins, ties, losses, misses, mean saving and two-sided exact sign p-values excluding only ties from the sign test. Retain all seeds and all 12 cumulative solution counts even after a hit.

Require **all eight** holdout comparisons to meet all of the following.

- More wins than losses and a two-sided exact sign p ≤ 0.003125, using 0.05 divided by 16 as a conservative threshold for this follow-up after eight earlier comparisons. The original decision remains unchanged.
- Mean saving of at least 0.10 generation per seed, including ties and misses.
- No more missed targets than the corresponding control.

A pass applies only to this larger holdout. Do not combine samples, extend the study, select a better endpoint or run another round to rescue a failed comparison. Report any failure. For reproducibility, publish all observations, check the arithmetic separately and compare a fresh replay against the record. A replay is not additional evidence.

The inference assumes independent seed-level signs with equal chances of either direction under the null. This tests two structures in the same synthetic domain. No inference about elapsed time, general intelligence, safety in the real world or scientific breakthroughs follows.
