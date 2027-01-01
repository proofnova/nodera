# Do the inherited rules still work on fresh instances?

The [inheritance experiment](inheritance-protocol.md) includes 42 tasks whose authors have already seen their public test inputs. The repaired door rule was developed after the answer was public. This second experiment tests **new examples of known rules**. Neither the rules nor the generators are a sample of all reasoning tasks.

A separate author receives only written specifications. Do not show that author any solver code, official puzzle grids, scores or existing generators. The author writes independent reference generators for four families chosen for their precisely describable geometry. Use a separate conversation and the same shared workspace with instructions limiting access. Freeze the selector and generators in public before generating the scored instances. The seed is the full lowercase commit hash of the first public commit containing the complete `tools/skill_cases.py`. No rerolls. Only synthetic test seeds may be used during development.

## Tasks

Generate 32 tasks per family in this order. Each has three demonstration pairs and two queries. Require 640 distinct input grids across the run and keep all 128 tasks.

1. **Hinges.** A diagonal arm reaching a hinge closes a three-cell opening. An arm one step farther from that hinge leaves it open. Remove both kinds of arms. Require both query types in each task.
2. **Frames.** Count isolated objects by color and place that many dots inside the two matching frames.
3. **Slides.** Move rectangular blocks to the opposite edge and erase marks on their tracks.
4. **Points.** Move each colored dot according to its specified displacement.

Give each selector just the demonstrations and inputs, with no answers, names, family labels or seed. Compare the previous fixed program with the unchanged inherited program. Materialize predictions for all tasks before comparing with reference outputs. Require all cells, dimensions and both first answers for a complete task. Count abstentions, invalid outputs and missing answers as misses. Report each group's complete tasks, correct inputs, gains, ties and losses against the previous program. Also report the uncorrected paired door rule on the hinge queries directly, without making that diagnostic an adoption criterion.

## Primary decision

Require at least 30 complete tasks out of 32 **in each family**, at least one net gain over the previous program **in each family** and no previously correct complete task lost anywhere. Publish row-level input and prediction digests and all results including negative ones. Do not tune after scoring. This is a check of specific skills under controlled variation. The unworked public tasks in the inheritance experiment remain a separate, harder transfer test. No people or human comparison are involved.
