# Can separate machines reproduce one shared catalogue of discoveries?

This test follows the [four-process experiment](batches.md). It uses independent whole worlds as the unit of distribution, following the map and reduce pattern described by [Dean and Ghemawat](https://research.google/pubs/mapreduce-simplified-data-processing-on-large-clusters/). It does not distribute a single world's internal state.

## Freeze before measurement

Use the unchanged default [sprint solver](https://github.com/proofnova/nodera/blob/e48a3d9b3631bd233b0b923f48e5fa9e2f8cd798/nodera/sprint.py) on Python 3.14. Alternate layered and mixed worlds for 1,024 successive seed pairs, starting at 510001 and 520001 respectively. Each ordered set has 2,048 distinct worlds. Each world has four communities, up to 4,608 proposals and a target of 32 verified discoveries. Retain every world, including those below target.

Use eight GitHub-hosted Ubuntu 24.04 matrix jobs and a separate serial reference job on the same frozen commit. Each job uses one Python process for solving. Hosted jobs use [separate virtual machines](https://docs.github.com/en/actions/concepts/runners/github-hosted-runners). Their physical placement and clock synchronization are unknown. Keep public workflow and job IDs. Do not include runner identifiers from the operating system or private network information.

## Three complete passes

Shard s in 0…7 receives the 256 consecutive world indices beginning at 256s. In pass p in 0…2, machine j in 0…7 runs shard (j+p) modulo 8. Each machine processes three different shards. The reference job solves the same full set three times in ascending shard order. Use separate old seeds 110001 and 130001 for one warm-up of each family per job. No calibration on the registered seeds.

For each world retain its family, seed, proposals, solved count, number of cross-community discoveries and the digest of its complete recipe list. Hash each ordered shard's canonical JSON rows. Publish the per-shard digests, counts, timings and the aggregate digest. An offline source replay must regenerate the ordered rows using the original renderer in reference mode. The serial and parallel runs together involve 12,288 world executions. The independent reconstruction is additional verification and is excluded from timing.

Time every shard from just before its first world through computation, validation and digest generation with a monotonic clock. Report serial work time, the slowest parallel worker's work time and the observed wall span from earliest start to latest finish across the eight workers, including launch skew between their measurements. Report whole job span from the hosted job timestamps separately. Do not replace a failed job or retry a slow measurement to pass. Missing, repeated, malformed or inconsistent results prevent a positive decision. Report host restrictions separately if a workflow cannot be launched.

## Decision

Require all 24 parallel and 24 serial shard receipts, a successful hosted job for every role, overlap of all eight parallel workers during measurement, exact equality of outputs and full coverage on each pass. Require aggregate serial work time divided by the observed parallel wall span **greater than 1**. Report per-pass comparisons descriptively. Queueing before the first measurement, installation and offline collection are outside the primary clock. Report shortfalls even if the slowest worker's own computation took less time than the serial reference.

This experiment tests bounded batch execution across multiple VMs. It cannot certify production traffic, real-time shared learning, unlimited scale or single-world speedup. A separate [TCP test](socketpool-protocol.md) measures response loss and worker replacement on one host.
