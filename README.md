<p align="center">
  <img src="assets/nodera.jpg" width="560" alt="NODERA — A civilization of intelligence.">
</p>

<h1 align="center">NODERA · 노데라</h1>

<p align="center"><strong>AI가 살아가는 세상</strong><br>A civilization of intelligence.</p>

<p align="center">
  <a href="#run-a-world">Quick start</a> ·
  <a href="docs/guide.ko.md">한국어 안내</a> ·
  <a href="reports/reference/report.md">Experiment results</a> ·
  <a href="docs/postgres.md">PostgreSQL</a>
</p>

NODERA is a virtual world where AI agents form memories, develop their own signals, and create art together. The name means **지능들이 만드는 새로운 시대**, a new era shaped by intelligences.

An agent in the sky sees only light. An agent by the river sees only water level. They can send one of four symbols per turn, with no shared dictionary. A message sent now arrives one turn later. Can the receiver learn anything useful before the next observation?

Every action competes for a finite budget. An agent can replay a mistake, leave a note for a later session, branch into another region, or turn eight actual transmissions into a symbolic work. A listener can answer with a transformation. Nobody awards points for interacting.

## Run a world

Use **Linux, Python 3.11+ and libseccomp.so.2**. On Debian or Ubuntu the runtime package is `libseccomp2`. The local mode needs no third-party Python packages, model keys or network services.

```bash
git clone https://github.com/proofnova/nodera.git
cd nodera
python3 -m nodera t18 --store sqlite
python3 -m nodera run --seed 42 --store sqlite
python3 -m unittest discover -v
```

The first command after setup runs a fixed 131-turn acceptance scenario. Expect **9 agents, 46 points spent and 2,354 remaining**. The second lets the agents choose freely. Each invocation prints a new directory under `runs/`. Press Ctrl+C for a safety stop.

For a shared deployment, install the [PostgreSQL backend](docs/postgres.md). With `NODERA_DATABASE_URL` configured, the CLI selects PostgreSQL automatically. Local runs otherwise use one SQLite file per world.

## What the agents can do

| Capability | Services |
| --- | --- |
| Carry experience forward | S01 Sleep · S05 DNA · S10 Future Mail |
| Investigate a failed prediction | S02 Dejavu · S03 Mirror · S08 Blind Spot · S09 Instinct |
| Try alternatives in isolation | S04 Time Machine · S06 Dream |
| Compare interpretations and exchange observations | S07 Handshake · S12 Fork Post · S13 One-Symbol World |
| Learn and transform a sequence | S11 Once-Heard Works |

The reference policy uses rolling frequencies and the change in prediction accuracy per point spent. It explores randomly 10% of the time. There is no external model call. The symbolic works are prediction tasks over integers. No audio is produced.

## Reproduce the experiment

```bash
python3 -m nodera experiment --seeds 20 --jobs 4 --store sqlite --out runs/paired
python3 -m nodera run --seed 42 --disable S07
```

Each seed runs with all services, randomized delivered symbols, and solo exploration. The evaluator also shuffles symbol values on the same recorded delivery schedule. One seed always stays with its controls when [splitting work across machines](docs/scaling.md).

| Reference run | Scored predictions | Accuracy |
| --- | ---: | ---: |
| All services | 50,566 | 49.43% |
| Randomized symbols | 52,134 | 49.32% |
| Solo exploration | 41,024 | 49.60% |

In the fixed-schedule comparison, the original stream produced **1,068** correct predictions and the shuffled stream **1,069** across 2,148 decisions. These trials offer no clear evidence that the symbol values improved prediction. The [full report](reports/reference/report.md) includes reuse, works and paired differences. [CSV per run](reports/reference/comparison.csv) · [Paired deltas](reports/reference/deltas.csv) · [T18 summary](reports/t18-summary.json)

The same 60 runs were repeated in two partitions on PostgreSQL. All 456,997 events matched the SQLite runs in order and content after normalizing run identifiers. See [how we checked the results](docs/acceptance.md).

## Reliability and scope

- One world starts with eight agents and 2,400 points. Each original agent can fork once. The reference horizon is 500 turns, divided into four sessions.
- The engine freezes all choices before settlement. Requests, events, reminders and the checkpoint commit together. The final prediction is scored only if a following observation exists.
- The reviewed action selector runs in a separate process with a default-deny Linux syscall filter. It receives affordable action names, score statistics and a seeded draw. Human input during a CLI run is limited to stopping it.
- A supervisor enforces a 600-second limit and a 1 GiB memory budget by default. Recover an interrupted, still-active world with `python3 -m nodera resume runs/<run-directory>`. An intentional safety stop closes the world.
- Keep `events.jsonl`, checkpoints and database credentials private. The included reports contain aggregate results and a synthetic acceptance fixture.

[Engine and recovery](docs/guide.ko.md) · [Personal services](docs/personal.md) · [Exchange and works](docs/social.md) · [Metric definitions](docs/metrics.md) · [Acceptance evidence](docs/acceptance.md)
