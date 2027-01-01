# Does seeing a suggestion help a person revise an answer?

**Status at registration: no participant results.** The software and analysis have been tested with synthetic choices. This is a prospective pilot plan for one cohort of 64 consenting volunteers. Publish the plan and page before recruiting. A demonstration, automatic test, preview, repeat visit or downloaded page by itself is never an observation.

## Design

- Use the exact offline page in `reports/live/pilot.html`. Its twelve-task bank has identifier `46c9e872e93b3322f20b6c00ed22d902f9253badcf718ecdb1568d1556f74e7e`. Each task has two demonstrations, one query and three choices. The target follows the generator's rule. Other interpretations of two demonstrations may exist. The program's actual first proposal is computed from those examples and query alone. The bank deliberately includes imperfect advice and does not estimate its prevalence in other settings.
- Recruit 64 distinct volunteers who understand the Korean instructions, one completed session each, with no previous access to the questions or key. Use the same file and instructions. Ask them to work alone without inspecting the code. Use the first 64 eligible completions in enrollment order and record invitations, declines, incomplete sessions, exclusions and reasons separately in aggregate. Never replace a completion on the basis of its answers. Record any deviation before reviewing outcomes. This is a feasibility target, not a power calculation.
- A person can decline or stop at any point. Explain who will receive the file, the intended analysis, retention and withdrawal arrangements before participation. A random local session number identifies a file. The page collects no name, contact, timing or device fields. It never submits data. Participants who choose to contribute must provide the file privately. Keep individual files out of public repositories, shared channels and published reports. Do not use a real response as a test fixture.
- The fixed order has six matched pairs, positions 1 and 7 through 6 and 12. One independent random bit per pair selects which member shows advice. The other requests a second unaided review. In both conditions the initial choice is locked before showing the review screen. A participant can keep or revise it. Reveal scoring only after all 12 final choices. The second member of each pair uses a larger grid. Repeated exposure, ambiguity and carryover may affect results.

## Analysis locked in advance

The unit of random assignment is one matched pair within a person. In each item let change equal final correctness minus initial correctness, each either 0 or 1. For each pair subtract the unaided change from the advised change. Sum these signed differences and divide by 384. Also report each arm's initial hits, final hits, corrections and losses. Do not treat the 768 item responses as independent participants.

Under the sharp null of no assignment effects, swap the two condition labels within each pair in all possible ways. Compute the exact one-sided probability of a sum at least as large as observed by convolving the two signed possibilities for each difference. Zero pairs can be removed from this calculation as both signs coincide. This randomization test presumes genuine independent bit draws and no selection by assignment or response. It cannot separate direct from carryover effects.

Require all three conditions for a positive numerical decision at exactly 64 complete sessions.

1. The mean change advantage is at least 0.05.
2. The one-sided randomization probability is at most 0.05.
3. Advice causes no more observed correct-to-wrong changes than unaided review.

Reject duplicate local IDs, extra fields, wrong bank, missing consent, incomplete or malformed records, and excess files. Report only pending status and sample size before the target. A completed computation is **unverified** until an independent reviewer checks the recruitment record, administration, assignments, consent and data provenance. A browser file cannot authenticate people, prevent repeat visits, or protect a public answer key against inspection. Publish only aggregate outcomes and limitations, including any failures. This design cannot establish general intelligence or the effectiveness of all human–AI teams.
