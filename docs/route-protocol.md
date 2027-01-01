# Collector inspection routes · comparison plan

This protocol fixes a narrow question **before scoring the NODERA planner on the archive**. Can an ordinary routing tool find shorter closed inspection routes than the visit orders in a public study of time-constrained human decisions? This is a secondary analysis of existing records. The source, schema, row counts, depot, path completeness and repeated layouts have already been inspected. The comparison cannot establish general intelligence, individual ability or a causal effect of cooperation.

## Fixed population

Use the [PathGame study by Dumnic and colleagues](https://doi.org/10.1155/2019/2351591) and its [public research archive](https://github.com/dculibrk/pathgame/tree/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts). Read `game_16103.csv` from `game_data.zip` with SHA-256 `90157e563115965647c0c2a83ef781c06c8ad17b635eae88eab34fdcc196e1e5`. Do not import or execute downloaded code.

Follow the [authors’ analysis script](https://github.com/dculibrk/pathgame/blob/a9c0ce12f17e0ad034fd629a13e55dd584cb63fb/data%2Bscripts/user_path_length.py) in skipping the first 64 data rows. Exclude tours that do not start and end at (300, 260), that omit a listed destination or that have an inconsistent destination count. Report all exclusions. Do not filter on human performance, time, difficulty or the algorithm’s result. Keep only aggregate statistics in the public report. The paper reports 16,053 solutions. The deposited file and filtering convention define this analysis population separately.

## Frozen scoring and planner

- Recover the order in which each distinct destination first appears on the recorded path. Remove every other cursor movement. Join consecutive stops by their shortest Manhattan distance, including the return to the depot. This gives full credit for removing detours. Use the same metric for the planner. The study rewarded time as well as distance. We compare distance alone.
- Give the planner the depot and a sorted set of coordinates only. Use the shorter of a nearest-neighbour route and horizontal and vertical serpentine sweeps. Break nearest-distance ties by x then y. Start each sweep with the lowest coordinate in its first nonempty line and reverse direction for each subsequent nonempty line. Break length ties in the listed order. Perform exactly two forward passes of ordinary 2-opt over all pairs of distinct nonadjacent edges, reversing on strict improvement. Do not fit parameters to the human results.
- Require every returned route to visit each stop exactly once between its two depot endpoints. Independently rescore it. Count invalid outputs as failures of the study. Include a nearest-neighbour-only baseline. No approximation ratio, optimality or speed claim is being tested.

## Decision rule

The primary unit is one eligible closed tour. Report strict wins, ties and losses for shorter route length, the mean within-tour percentage reduction and pooled distances. A positive descriptive result requires **both** shorter routes on more than half of all eligible tours, with ties kept in the denominator, **and** a positive mean within-tour reduction. Publish negative and mixed results too.

Report two sensitivity checks. Give each observed user identifier equal weight on mean within-tour reduction, and compare against the shortest observed human ordering per distinct destination set with each layout weighted once. Publish the same primary comparison by destination counts 1–49, 50–99, 100–149 and 150 or more. Repeated tours, repeated layouts and identifiers are dependent. These are descriptive census summaries of the eligible archive. There is no random sample of humanity and no claim that an identifier is one unique verified person.
