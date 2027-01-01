# When people review a suggestion, how often do they recover or lose a correct decision?

Use the external [Gomoku archive by Kim, Heo and Kim](https://doi.org/10.5281/zenodo.23526490), CC BY 4.0, and credit the authors in the report. This is a retrospective reanalysis of recorded initial and final choices. It is independent of the [64-person NODERA pilot](live-protocol.md). The participants reviewed predefined AI advice. We do not know the generating model. There is no second unaided review arm. A change cannot be attributed solely to AI.

## Record selection

Use only `AI_Assisted_Congruence_Data.zip` at SHA-256 `c8bd988705389ca4c469d2ddaed101ce9316ec36f479a6202749b87802dcc305`. The Agreement archive duplicates observations. Read only columns A through I of the Data worksheet. Do not export participant identifiers, session rows, gaze data or answers. Before registration we inspected documentation, file layout, coverage and coding without calculating gains, losses or comparative performance.

Require each of 40 participant codes to have ten sessions of twelve unique trials, five sessions per time condition, a constant time limit within each session and binary correctness, agreement and final matching flags. Use all 4,800 rows. Report seven seconds and unlimited time separately. No pooling to rescue a decision.

## Primary decision

For each person in each condition, count initially wrong to finally correct (recoveries) and initially correct to finally wrong (losses). The difference divided by 60 is that person's change. Count people with positive, zero and negative changes. Test positive versus negative counts with a one-sided exact sign test, dropping ties, probability 1 if all tie. Use the exact fraction for the decision. The 2,400 rows in one condition are not independent people.

Require **both** time conditions to have a mean gain of at least five percentage points (120 net corrections out of 2,400) and a one-sided probability at most 0.025 each. This Bonferroni rule uses two comparisons. The sign calculation assumes independent people with equiprobable change signs among non-ties under the null. The same people appear in both conditions.

Report the eight initial, advice and final correctness combinations per time condition. Report initial, advice and final correct counts, gains, losses and whether final performance exceeded the advice alone. Also break recoveries and losses down by whether initial and proposed moves matched. Recheck counts separately in PostgreSQL. Publish the complete decision, including failures. A positive result is evidence of observed revision in this sample. It does not show a causal effect, a guarantee against harm or any NODERA participant outcome.
