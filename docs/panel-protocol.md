# Can the route planner beat the best recorded order on a shared layout?

This plan fixes a **retrospective** comparison before calculating the new panel scores. The [original PathGame analysis](route-protocol.md) already covered the whole archive, including a [best-per-layout summary](../reports/evidence/routes.json). A layout seen under only one identifier could enter that summary. Here we ask a narrower question about layouts attempted under at least two distinct identifiers.

We inspected layout and identifier frequencies before choosing this test. Of 13,180 eligible layouts, 13,174 had only one identifier. Four had two, one had three, and one had twelve. That leaves **six layouts**, with only three in each half. We will keep all six whatever their results. The halves are a check on consistency within a previously examined archive. Neither is a new sample.

## Frozen inputs and scoring

Use the [PathGame paper](https://doi.org/10.1155/2019/2351591) and the [authors’ archive](https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/game_data.zip). The archive SHA-256 must be `90157e563115965647c0c2a83ef781c06c8ad17b635eae88eab34fdcc196e1e5`. Read only `game_16103.csv` and never execute archived code.

Keep the NODERA 0.10.0 extraction and planner fixed. The SHA-256 values below use LF line endings.

- [Extraction and independent distance check](../tools/study_routes.py) — `3dfb786104b0e71f3af8b93dfddac6ab2c6391ddb52b8553f1f47be88241de77`
- [Route planner](../nodera/inspection.py) — `bf6c6eb9717406296731f7d9d876c72886e55ca0106bd929256ae018bcdabe25`

1. Follow the [authors’ convention](https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/user_path_length.py) of skipping the first 64 data rows. Use the prior checks for a closed tour from and to (300, 260), 1–256 distinct non-depot destinations matching the stated count, and a recorded visit to each. Require the original census of 16,103 rows, 26 open tours after the prefix, 16,013 eligible tours and the layout frequencies above. Stop on a discrepancy.
2. A layout is the complete set of destination coordinates sorted by x, then y. Count distinct archived `userid` values as strings within each layout. A participant may have played repeatedly. Retain every eligible attempt for determining the minimum, including repeated attempts under one identifier. Include a layout only if at least two distinct identifiers contributed eligible tours. Each qualifying layout has one vote.
3. For each recorded tour keep the first visit to each destination in order, dropping all detours. Sum Manhattan distances between consecutive stops, including the depot at each end. Let **H** be the smallest of these distances for the layout. This is the strongest observed order under this metric across all eligible attempts on that layout.
4. Give the frozen planner only the depot and sorted coordinates. Use the unchanged shortest of nearest-neighbour and two serpentine starts followed by exactly two forward 2-opt passes. Let **P** be its independently recomputed closed Manhattan distance. Require exactly one visit per destination, correct endpoints and agreement with its reported length. Any invalid output fails the study. No tuning, warm starts from recorded paths, extra passes or replacements.

## Split and decision

Serialize each sorted layout as a compact JSON array of integer pairs, using ASCII, no spaces and no trailing newline, for example `[[30,60],[60,30]]`. Order layouts by ascending hexadecimal SHA-256 of those bytes, breaking a tie by the sorted coordinate tuple. Assign the first three layouts to A and the remaining three to B. All attempts on a layout remain together. The planner is unchanged across halves.

For each of the six layouts a strict win means **P < H**, a tie means **P = H** and a loss means **P > H**. The percentage reduction is **100 × (H − P) / H**. Require **both** a strict majority of wins counting ties in the denominator **and** a positive unweighted mean reduction in **each** of the full panel, A and B. Use exact integer or rational comparisons before rounding. A failure anywhere means the combined criterion is unmet.

Report exclusion counts, layout and eligible-attempt counts, wins, ties, losses, sums of best recorded and planned distances, and mean within-layout percentage reduction overall and in each half. Give descriptive breakdowns by destination count (1–49, 50–99, 100–149, 150+) and distinct identifiers per layout (2, 3–4, 5+). Keep empty bands visible. Do not use either breakdown to change the decision.

## Independent lower-bound check

For each vertex, including the depot, sum its distances to its two closest distinct other vertices. Sum those quantities across vertices, divide by two and round up to the nearest integer. With only one destination use twice its distance from the depot. Every vertex of a closed tour has two incident edges and each edge is counted twice, so this is a lower bound on the shortest closed tour. Fail on any distance below the bound. Report separately how often **H** and **P** equal the bound. A gap above it cannot establish that a shorter tour exists. This check has no role in the win criterion.

Publish only aggregate results, without identifiers, paths or individual scores. The original game rewarded speed as well as distance. An identifier need not correspond to a unique person, and the same identifier may occur in multiple layouts. These six comparisons describe the best recorded orders in this small panel. They cannot establish general superiority over people, specialist performance, elapsed-time gains or real-world routing safety.
