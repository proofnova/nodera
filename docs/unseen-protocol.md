# Do the four repairs help on a different public benchmark?

The [frozen extension](https://github.com/proofnova/nodera/tree/26e352f729fde974e7c7ea9fd1a66bfd13f1d0b8) previously added no training hits attributable to the four repair families. Test it unchanged on [ARC-AGI-2](https://github.com/arcprize/ARC-AGI-2/tree/f3283f727488ad98fe575ea6a5ac981e4a188e49/data) ([Apache-2.0](https://github.com/arcprize/ARC-AGI-2/blob/f3283f727488ad98fe575ea6a5ac981e4a188e49/LICENSE)). The authors of ARC-AGI-2 chose these problems independently of our repair study. Both splits are public. “Unseen” means this project has not scored them yet. Before registration, inspect metadata, manifests, dimensions and overlap only. No selection on performance.

## Exclude repeated tasks before scoring

Use the [ARC-AGI-1 files and manifest method](partnership-protocol.md). Check the two new manifests below, then remove each ARC-AGI-2 task with **either** an old filename **or** a repeated prompt. Compare prompts by the sorted multiset of demonstration input/output pairs and sorted multiset of test inputs without test targets. Ignore presentation order. Stop on a changed manifest, count, duplicate eligible name or duplicate eligible prompt. Similar tasks can survive these checks.

| Public split | File manifest SHA-256 | Original | Eligible tasks | Test inputs |
| --- | --- | ---: | ---: | ---: |
| Training | `6dad1b32f6789d13ee8c8dc48feb1cb72fb8f4309ccb522ac33d071b58eb37b3` | 1,000 | 233 | 274 |
| Evaluation | `2bc87fb06f02d8524bf8fec43ba1b419895b01820fdd2d3e3e156982d9d9d8ad` | 120 | 114 | 161 |

## Score and publish even on failure

Use the four LF-locked sources and calling conventions in the [original protocol](synthesis-protocol.md). Pass only ordered demonstrations and one query to `synthesis.compare`. Materialize all 435 predictions before grading. Count an abstention, a wrong dimension or any wrong cell as a miss. Count a task only if **every** input is answered correctly on the first proposal. Require at least **one additional fully solved task in each split** whose newly solved inputs all use a first rule of `tiled_shadow`, `border_motifs`, `overlap_*` or `detour_*`. Do not count gains from unrelated spatial rules towards that decision. No losses allowed. No pooling or post-score changes.

Report original and extended first and up-to-three performance, coverage, targeted and other gains, a row per task with prediction digests, and the exact protocol commit. This is a test of transfer to a different benchmark, separate from the purpose-built synthetic tasks. The sample and trial budget differ from the official benchmark. Do not infer a human comparison, a private leaderboard score, or general intelligence.
