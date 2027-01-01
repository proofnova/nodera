# Can a standard circuit optimizer improve the shared-layout comparison?

This is a **retrospective** follow-up on six previously scored PathGame layouts. Both the
[panel](panel.md) and [refinement](refinement.md) won 2, tied 0 and lost 4 against the best
recorded orders. Each won once per half. Total lengths were 38,640 for the recorded
orders, 37,800 for the panel planner and 37,200 for refinement. These results were known
before choosing this procedure. Neither prior failure changes. Freeze this plan and then
the source before evaluating the new optimizer on any of these layouts.

## Same inputs and decision

Reproduce the [frozen panel](panel-protocol.md) with the [refinement replay](../tools/study_refinement.py)
on the authors' [PathGame archive](https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/game_data.zip),
SHA-256 `90157e563115965647c0c2a83ef781c06c8ad17b635eae88eab34fdcc196e1e5`.
Read only the CSV. Check all exclusions, the census and previous panel aggregates. Of
16,103 records, 64 prefix rows and 26 open tours were excluded, leaving 16,013 eligible
attempts across 13,180 layouts. Retain all 2,826 attempts on the six layouts shared by
at least two identifiers. Keep the panel's ascending SHA-256 order of compact sorted
coordinate arrays and its first-three A, last-three B split. Check the reproduced
refinement aggregates against the published report as well.

For each layout, H is the shortest recorded first-visit order after removing detours
across all eligible attempts. Both H and the new length T include Manhattan travel from
and back to (300, 260). Give each layout one vote. Require a **strict majority** of T < H
and a **positive unweighted mean** of (H − T) / H, overall and separately in A and B.
Ties remain in the denominator. Evaluate before rounding with integer and rational
arithmetic. Report wins, ties, losses, attempts, distance sums and mean percentage savings
in all three groups, plus the panel's descriptive bands. No other result changes this
decision. Keep every layout, including unresolved optima and losses.

## Fixed procedure per layout

Give the optimizer only the depot and lexicographically sorted destinations. Index the
depot first. Use no recorded orders, scores, frequencies, split or shared search state.
Recompute the unchanged [refinement](../nodera/refinement.py) as a feasible starting tour.
Use NumPy 2.4.2, SciPy 1.17.1 and OR-Tools 9.15.6755 for generation.

1. Obtain a lower bound from the standard symmetric traveling salesman linear relaxation.
   Include all undirected edges in index order, each in [0,1], vertex degrees two,
   objective total Manhattan length. Run HiGHS dual simplex for at most 16 LP solves.
   After each, add subtour constraints for every disconnected support component. If
   connected, use depot-to-each-other-vertex minimum cuts on the support instead. Round
   capacities to millionths and add cuts of capacity below two. Use the smaller side of
   each cut, lexicographically first on a tie, deduplicate and sort. Stop when no new cut
   remains or the solve limit is reached. Retain the strongest checked bound, earliest on
   ties, including the panel's incident-edge bound.
2. Use the standard OR-Tools CP-SAT circuit constraint, one Boolean per directed arc,
   no self-loops. Include both directions of every edge of length at most three times
   the minimum pair distance, plus both directions of every starting-tour edge. This
   restriction controls search cost and may exclude optimal tours. Use ascending index
   order, a single worker, seed 42 and linearization level 2. If the starting length
   exceeds the bound, first seek a circuit at the checked bound for up to 20 deterministic
   time units. If none is returned, minimize length for up to 20 more deterministic units
   with the same arc set and starting tour as a hint. Keep the shortest feasible route
   returned, retaining the incumbent on equal lengths. No time-based restarts, replacement
   layouts or further tuning.
3. Reject an invalid route or inconsistent length. Each route must be one closed cycle
   visiting every destination exactly once. Recompute the integer length independently.
   Reject any bound above a known feasible length. Report the absolute gap T minus the
   checked lower bound. Claim global optimality **only** when this gap is zero, even if
   the restricted circuit solver reports an optimum.

## Offline certificate and scope

For a subtour set S use the inequality that at most |S| − 1 selected edges lie inside S.
Round degree multipliers y and nonnegative subtour penalties z to millionths. In scaled
units, start with 2 sum(y) − sum((|S| − 1) z[S]). For **every** undirected pair i,j add
the lesser of zero and its scaled cost minus y[i] and y[j] plus all penalties for sets
containing both endpoints. This is the usual LP dual bound with edge upper bounds.
The correction covers all rounding error, since each edge is selected at most once.
Round up to a multiple of twice the greatest common divisor of all coordinate offsets
from the depot. A closed rectilinear walk has equal positive and negative travel on
each axis. Check this bound with integers independently of the solver.

Publish the machine routes, coordinates and certificates, and aggregate comparisons.
Publish no identifiers, recorded paths or participant rows. Distinguish the offline
certificate check from replaying the human extraction with the pinned archive.
The game also rewarded speed. This is a specialized optimizer using additional
computation on six familiar layouts, with 2,815 attempts concentrated on one of them.
It cannot establish general human superiority, learning, elapsed-time gains, independent
replication or performance on new layouts.
