# Do all eight workers compute at once when each receives 12 times as much work?

The first [hosted run](https://github.com/proofnova/nodera/actions/runs/53233399815) used 256 worlds per shard. Some workers finished before the last began. Keep its [timings and receipts](../reports/fleet/receipts.json) and its failed concurrency criterion. This is a separate scale test with fresh worlds.

Use the [original plan](https://github.com/proofnova/nodera/blob/4a5d8cc7718abf908cc4bd7cf80a052ae8c8077f/docs/fleet-protocol.md), the same one-process implementation per machine, the same 8 distributed roles plus one full serial reference, and the same three rotations and warm-ups. Only these workload parameters change.

- Each contiguous shard now contains **3,072** worlds. Alternate 12,288 consecutive pairs starting at layered 610001 and mixed 630001. There are 24,576 distinct worlds and 147,456 solver executions including the serial comparisons. The offline reference renderer sees each world once more outside measurement.
- Job timeout is 20 minutes to accommodate the larger serial comparison. No waiting barrier or intentional slowdown is introduced. Use UTC clock readings for observed overlap. Report the full job span separately using hosted start and finish timestamps where available, with the first and last runner log timestamps as a reproducible approximation where unavailable.
- Keep the same pass criteria. All nine jobs must finish successfully, all assignments must be present exactly once per role and pass, all outputs must match the independent reconstruction, and all eight distributed workers must have a common interval during measurement. The sum of serial work durations must exceed the parallel wall span including start skew. Preserve any miss. Report elapsed work and job time separately.

Neither the short nor the sustained run sends inputs directly between machines. The reducer gathers each job's shard receipts from the workflow logs after processing. Measurements apply to this independent batch on hosted virtual machines. They cannot quantify real-time inter-host latency, traffic capacity or the effect of each worker on a shared world.
