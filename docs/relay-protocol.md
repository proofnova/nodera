# Faster discovery under changing task structure

This follow-up to the [ledger study](ledger-protocol.md) tests a new policy. The earlier study missed its combined criterion. The rules here are fixed before scoring any of these seeds. The reference code for the task and both baselines is [NODERA 0.9.0](https://github.com/proofnova/nodera/tree/4aea94a53f6cd2500f4370b907aa81e534b8bae8/nodera).

## Paired worlds

Each seed has four societies, eight starting operations, 64 targets, four rounds of 24 proposals per society per generation and 12 generations. Score all 4,608 proposals per arm, including repetitions. Verify every claimed solution on the same hidden boards. Count the union of certified targets. Use the original policy for generation one in every arm, with identical scores and proposals. Schedulers may use known recipe lengths, previous attempts and certificates. They cannot see the task builder, answers, hidden boards or an unscored candidate's output.

| Family | Cohort A | Cohort B | How to make the 64 targets |
| --- | --- | --- | --- |
| Layered | 60001–60064 | 70001–70064 | Unchanged [loom](../nodera/loom.py) world. Each of eight layers joins pairs from the immediately preceding layer. |
| Mixed | 80001–80064 | 90001–90064 | Keep the original primitives, palette, public example and examiner. Start with the same primitive-pair construction. In every later layer join one member of the previous layer with one from **any strictly earlier layer**, including primitives, in either order. |

For mixed tasks use the stream `relay:mixed` at turn zero, with primitives as layer zero. Enumerate previous layer first, then all earlier layers in creation order, then both orientations, and shuffle. For the first layer enumerate all ordered primitive pairs once. In each layer accept the first eight distinct new permutations, rejecting the identity and all previously known operations. Shuffle the complete list before assigning target IDs. A generation or validation error fails the run. Do not replace a seed.

## Comparison groups

1. **Original.** Run the unchanged four-cycle proposal and review policy, sharing across societies at generation boundaries.
2. **Ledger.** Reuse the 0.9 coordinated ledger. From generation two it plans all 384 proposals from the preceding generation's catalogue before publishing further successes.
3. **Relay.** From generation two, publish all new certificates after each of the four rounds. Every society can use the preceding round's discoveries. Remember unproductive ordered pairs across rounds and societies, and reserve pairs within a round so two societies do not duplicate a trial while another legal pair remains.
4. **Three controls for the relay.** Run the same rounds and choices with private histories and reservations, shared histories without reservations, and private histories without reservations. All four relay policies share successful recipes and use the same per-society random streams. Private histories contain that society's own attempts plus publicly certified recipes. Shared histories include every attempted pair, even if it failed or duplicated an existing result.

In each relay round, filter by the original length cap. For each society order untried pairs before tried pairs, and within each group interleave equal-length and unequal-length pairs, starting with equal lengths. Shuffle each length class using the seeded society stream. Allocate one slot at a time in round-robin society order. Each society avoids repeating itself in this round. With reservations, skip pairs already assigned in this round whenever a different pair is available. Exhaust distinct legal choices before cycling. Publish certificates only after all 96 slots have been chosen. The two switches test the effect of sharing prior unsuccessful attempts separately from avoiding simultaneous collisions. Comparing the entire relay with either older policy changes several things at once, including communication frequency.

## Endpoint and decision

Use the [original endpoint](learning-protocol.md). Count complete generations before first reaching 32 certified solutions. A first-generation hit has wait zero. A miss by generation 12 has wait 12 and is reported separately. Positive saving equals control wait minus relay wait. Each seed has equal weight. Report all paired observations, misses, wins, ties, losses, means and exact two-sided sign-test p-values (omit ties for that test only).

There are eight primary tests, two baseline comparisons in each of four cohorts. Require **all eight** to have positive mean savings, more wins than losses and p ≤ 0.00625 (0.05/8). If any fails, the combined claim fails. No pooling, seed replacement, alternate cutoffs or extensions. The sign test assumes independent fair signs under the null across seeds within each comparison. The two families share an underlying mosaic language.

Publish the four relay cells in each cohort, including mean wait, mean final solutions and mean repeated ordered pairs across the full run. Estimate each switch at both settings of the other using paired differences. These are descriptive analyses. Count a repeated pair across all societies whenever it has already occurred anywhere in the run. No benefit in either switch is assumed.

A positive decision concerns generations to a fixed target with equal proposal budgets in these two synthetic task families. It does not imply lower elapsed time, lower communication costs, a universally faster policy, general intelligence or faster real scientific progress.
