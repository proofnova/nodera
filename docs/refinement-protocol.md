# Can a shared route search improve the six-layout result?

**Exploratory redesign after a failed comparison.** The [frozen panel](panel-protocol.md) produced two shorter routes, no ties and four longer routes for NODERA 0.10.0 against the best recorded orders. The mean within-layout saving was positive, but the majority criterion failed overall and in both halves. We have seen those results. This plan fixes one follow-up before scoring the new method. It reuses exactly those six layouts. A favourable result cannot reverse the previous decision or supply independent confirmation.

## Inputs and checks

Keep the [PathGame archive, extraction, planner hashes, exclusions, grouping, scoring, layout order and split](https://github.com/proofnova/nodera/blob/746d93b5df5cdd8642ff63af9df188f146ca4338/docs/panel-protocol.md) unchanged. Require the same 2,826 eligible attempts across six qualifying layouts, the same A and B halves and the same aggregate results as [the original panel](../reports/panel/summary.json) (SHA-256 `f4155220ce0c0d8f54a282c510d7f1d091e6375999752a5ed3ba32288247a698`, LF). Do not run downloaded code. Use Manhattan distance, including both legs to the depot.

The new optimizer receives only the depot and sorted distinct coordinates. It cannot read human orders, distances, identities, frequencies, split assignments or previous evaluation files. All search state belongs to one layout and is discarded before solving the next. Require a closed tour visiting every destination exactly once and an independent length check for each candidate. Reject any invalid candidate or any length below the two-edge bound in the panel plan.

## One fixed search budget

Evaluate 24 candidate routes per layout in six waves of four. A worker is a deterministic search variant, which can run sequentially. Within each wave the four searches start without seeing that wave's other results. At its end retain the shortest route seen so far, with ties kept by earliest slot. Publish this route to the next wave. This shared best route is the entire information passed between searches.

- **Wave 1.** Keep the unchanged 0.10.0 route as a candidate, then run local improvement on a copy of it. The other two starts are horizontal and vertical alternating sweeps. Sweep all vertices including the depot, visiting nonempty lines in increasing order and moving in increasing coordinate order on the first line, reversing direction on each subsequent line. Rotate each cycle to put the depot first and close it.
- **Wave 2.** Use four sweeps with a return lane. For each sweep orientation in the order above, set aside first the minimum and then the maximum inner coordinate as a separate start. For horizontal sweeps the inner coordinate is x, for vertical it is y. Sweep the other vertices as before starting on the reserved side, then append the reserved line in descending outer coordinate order. Rotate and close at the depot.
- **Waves 3–6.** In each wave, one worker builds a nearest-neighbour tour from the depot, choosing uniformly among tied nearest destinations in lexicographic order. The next two copy the shared best and apply one or two four-cut perturbations respectively. Sample four distinct cut indices from 1 through the destination count, sort them, and split the closed list at those indices into A, B, C, D, E. Rejoin as A, D, C, B, E. The last worker copies the shared best and reverses four segments in sequence, each defined by two distinct random destination indices in ascending order, both included. Skip a perturbation only if there are too few destinations for its cuts.
- Give each randomized candidate a fresh Python `random.Random(42 + slot)`, counting slots from 1 to 24 in the listed order. Use `choice` for nearest ties (including a singleton) and `sample` without replacement for each set of cuts. No random restarts or new seeds beyond the listed budget.

Locally improve every candidate except the untouched first one. Use the following deterministic descent, with no deadline-dependent early termination.

1. Repeatedly scan all pairs of non-adjacent edges in the baseline's forward order. Immediately reverse the intervening segment on a strict reduction. Stop 2-opt when a complete pass makes no change.
2. Scan contiguous chains of one, two and three destinations, in that order. For each length visit the current start indices in increasing order. Relocate the chain, preserving its direction, to the best strictly improving insertion edge outside the chain. Consider both depot edges, skip edges incident to the chain, and break equal gains by earliest edge in the current route. Apply at most one move at each start index before advancing. This is an Or-opt relocation pass.
3. If the relocation pass changed the tour, repeat from step 1. Otherwise return it. Every accepted move decreases an integer length. No optimality claim is made.

## Two required comparisons

1. Compare the refined distance **R** against the best observed first-visit distance **H** on each layout. As before, require a strict majority of **R < H** with ties in the denominator and a positive unweighted mean of **(H − R) / H**, both overall and separately in A and B.
2. Against the unchanged planner distance **P**, require **R < P** on at least four of the six layouts and **R ≤ P** on all six. Retaining the baseline makes a regression an implementation error.

Both comparisons must pass. Use exact integer or rational checks before rounding. Report both sets of wins, ties, losses, distance totals and mean within-layout percentage savings overall and in both halves, as well as counts of bound equalities. Keep the panel's descriptive size and identifier bands. Publish aggregates only, including failures. No replacement, retuning, extension or alternative cutoff.

The extra search spends more computation than the baseline. This design evaluates the combined search procedure and cannot isolate an effect of cooperation or establish faster execution. Recorded orders came from a timed game. These six previously examined layouts cannot establish general human superiority for either side, deployment safety or performance on unseen problems.
