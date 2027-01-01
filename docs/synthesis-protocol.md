# Can we learn from the four remaining failures?

## What we know before this run

On the [previous first-input comparison](induction.md), four evaluation filenames had both `human_three == 0` and `machine_three == 0` in the [published table](../reports/induction/trials.csv) (SHA-256 `5cf8780563e552f6807ab0bf76ec6595ec2fbbc524ef1c066bdbace4d0de80eb`). They are `310f3251.json` (7 observed people), `79fb03f4.json` (6), `8719f442.json` (7) and `a8610ef7.json` (8). This definition uses exact grid comparisons. Two submissions on `310f3251.json` were marked solved in the archive despite not matching the official first target. We retain the original definition and flag the discrepancy. A small group missing a task cannot establish a human limit.

Developers saw the four sets of demonstrations, unlabeled first queries and earlier aggregate outcomes. These informed the tile and pattern rules. There was no manual inspection of target grids for this development step. Targets are public and the earlier scoring harness used them. This is a **targeted repair** study. It cannot serve as an independent test of discovery. We also freeze a distinct test of the entire extension on the 400 public training tasks, which have not been scored in this project at registration.

## Frozen programs

Use these LF source digests, the raw task bytes and both manifest digests specified in the [archive plan](partnership-protocol.md). The human replay there continues to use only the original solver. This experiment needs no participant-level file.

| Source | SHA-256 |
| --- | --- |
| [Original](../nodera/induction.py) | `dce418726f01ecde88b663c97240bbf3c10cad013d1b1df1c00feefa507e06a6` |
| [Tile rules](../nodera/tile_rules.py) | `deba0530c794e9760df869c2e7ba61b18b2d56c578e66583abf422c7dbabf280` |
| [Pattern rules](../nodera/pattern_rules.py) | `0e1a696b770081ed7028454ce5b6d62e2ac3fb7c48241245c4d3f08e20b559c8` |
| [Combination and spatial rules](../nodera/synthesis.py) | `ef668f99220dc88ab0e52b84f7188ed43ea39de34be52e1417f35a91a67b753c` |

Run `synthesis.compare` independently for all 416 training inputs and 419 evaluation inputs. Supply only the ordered demonstration pairs and one query. Supply no filename, test outputs, answers from people or other queries. Preserve every original proposal in order when present. On an abstention only, add up to three distinct predictions in the frozen order from tiling, reflection or detour patterns, and spatial rules (panel masks, enclosed regions, self-stamping and connecting colors). Each candidate rule must explain all demonstrations. No fitting between tasks. Record all predictions in memory before grading any of them. Check the ordered original first-input prediction digest against the earlier table on every evaluation task. Stop on mismatch.

## Decisions fixed before scoring

1. **Targeted recovery** (`criterion_met`) requires an exact first prediction on the first test input of **all four** named tasks. An abstention or any wrong cell, dimension or color fails that task. Separately report hits among up to three distinct proposals. No partial credit, reordering or second run after seeing labels.
2. **Transfer of the extended program** (`transfer_met`) requires at least one net additional task solved in **each** 200-task training half, with zero losses in either half, on first predictions. Split in ascending ASCII filename order. Count a task only if **every** test input is correct. The no-loss condition is a design invariant, not independent evidence. Attribute additional hits to the actual rule family and separately disclose whether the four targeted families alone added hits on training. Transfer of the whole extension does not imply transfer of each rule.

Report the same full-task counts for both complete splits and the other 396 evaluation tasks. Also report first-input-only counts, the secondary all-input result allowing up to three guesses per input, and proposal coverage. In evaluation only, measure how often at least one person within three attempts **or** the extended list within three proposals matched the first target. That retrospective union requires the answer key to choose winners. It is an upper bound on this archive, never a deployable selector or a live collaboration score.

Publish aggregate task rows, prediction digests and the protocol commit. Publish no answer grids or participant identifiers. The two decisions stand separately even if only one passes. Neither test measures general intelligence, sample independence, scientific novelty, or performance against humanity.
