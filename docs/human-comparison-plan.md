# Comparing NODERA tools with recorded human decisions

We are testing a claim about whether NODERA can perform above human levels. We chose three tasks with public, checkable human responses. Before computing the new scores we fixed a separate question for each task.

| Capability and protocol | What the machine receives | Primary comparison |
| --- | --- | --- |
| [Remembering and applying an explicit rule](alphabet-protocol.md) | Typed letters and a digit, plus a hand-coded algorithm | Mean accuracy across the same sequences as the 91 completers |
| [Planning a route](panel-protocol.md) | A depot and a set of destinations | Best recorded distance on each of six layouts with multiple participant identifiers, with a consistency check in both halves |
| [Inferring a rule from examples](induction-protocol.md) | Example grid pairs and one input grid | Exact first-answer accuracy versus the mean human success fraction per task across all 400 evaluation tasks |

The three primary criteria must **all** pass to report an advantage on all three measured endpoints. Never average these metrics, discard a failed task or substitute a secondary measure. Each study separately retains comparisons with stronger references when available, including accuracy ceilings and tasks solved by at least one person. Failure to clear a criterion does not prove what is impossible for future systems.

Even three successes would only describe three different specialist procedures against these particular records. They are not a single general learner. The populations, tools, time limits, incentives and inputs differ. Two tests provide participants with explicit rules, and a hand-written algorithm has a substantial advantage on exact symbol manipulation. ARC problems are publicly accessible. The route archive has already been analyzed. No new human participants are recruited.

A credible broader evaluation would first define a precise claim, a target population and a range of tasks. It would require a single frozen system with a budget, new tasks held by independent evaluators, matched conditions and fresh human and expert comparisons. It should assess adaptation, errors, costs and adverse effects, with a replication by another group before any generalization. We will leave that claim open regardless of this study's outcome.
