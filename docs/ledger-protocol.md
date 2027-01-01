# Follow-up study · coordinating experiments across generations

The [first discovery-speed study](learning-protocol.md) fell short of its replication criterion. The two mean savings were 1.15625 and 0.9375 generations, with two-sided sign-test p-values of 0.000035882 and 0.061428. That study compared sharing successes with inheriting only local tools. Its result stands. This new protocol addresses a different intervention and is fixed before evaluating either new cohort.

## Question and controls

Can societies reach 32 verified solutions sooner by **sharing a record of tried recipes, including failures, and dividing up the next experiments**? All groups share successful recipes. Use the same fixed 64 mosaic tasks per seed, initial tools, four societies, 96 trial slots per society per generation, 12 generations and [waiting endpoint](learning-protocol.md). Generate the first generation with the original sharing policy, logging which pairs each society tried. Its scores must match across every arm.

1. **Coordinated ledger.** In subsequent generations, all societies start from the same previously verified catalogue. Schedule untried ordered pairs of known tools first. Prefer equal recipe lengths, then equal length bands (bit length), then the remainder. Randomize within each priority using a seeded stream. Divide the selected pairs round-robin across four societies. No proposed order or result enters this ranking. Fill unused slots with previously explored pairs after exhausting fresh pairs.
2. **Local ledgers.** Same ranking and previously verified catalogue, but each society sees only its own attempt history and schedules its own independent batch. Independent proposals may overlap. The comparison tests shared attempt history and joint scheduling together.
3. **Original sharing.** Use the unchanged cooperative invention policy as a practical baseline, including its four within-generation cycles. A difference vs this policy cannot be ascribed solely to record keeping.

Both ledger arms construct candidate sets once per generation. Test every proposal, including repeats, against the same public examples and independent examiner. Update the catalogue after the entire generation. Count repeated ordered recipe pairs across the run separately from trial slots. An equal trial budget does not mean equal coordination cost, memory or wall-clock time.

## Evaluation fixed before scoring

Use seeds 40,001–40,064 and a second cohort 50,001–50,064. For each cohort and each control, measure the paired saving in waiting generations using the original bounded endpoint. Publish hits, misses, all per-seed counts, losses, ties, sign-test values and observed duplicate trials. No post-hoc exclusions, extensions, alternative thresholds or pooling for a passing decision. Require positive mean savings, more wins than losses and a two-sided exact paired sign-test p ≤ 0.0125 (0.05 divided by four comparisons) for **all four comparisons** to declare a replicated result. If any comparison fails, report the overall criterion as unmet. These are new experiments on the same synthetic task generator, with no claim of faster progress in every discipline.
