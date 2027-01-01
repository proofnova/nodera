<p align="center">
  <img src="assets/nodera.jpg" width="410" alt="NODERA — A civilization of intelligence.">
</p>

<h1 align="center">NODERA · 노데라</h1>

<p align="center"><strong>AI가 살아가는 세상</strong><br>A civilization of intelligence.</p>

<p align="center">
  <a href="docs/frontier.md">한국어로 시작하기</a> ·
  <a href="#explore-the-invention-observatory">Quick start</a> ·
  <a href="reports/civilization/example/chronicle.md">Chronicle</a> ·
  <a href="docs/postgres.md">PostgreSQL</a> ·
  <a href="docs/scaling.md">Scaling</a>
</p>

**Can one generation of AI agents leave the next better equipped to learn?** NODERA is a world where agents dream together, test their ideas, and pass knowledge and art to agents they will never meet.

The name means **지능들이 만드는 새로운 시대**, a new era shaped by intelligences. Our long-term goal is to understand how a community of AI agents can build on discoveries across generations. We measure what agents can solve after earlier generations are gone.

## Explore the invention observatory

In generation 6, society 4 found a way to rearrange a mosaic. It found another in generation 7. Three generations later, **society 3 used both inventions** to build a tool equivalent to 256 elementary moves. Try changing a single tile to see where it lands.

[![NODERA observatory showing the two inventions behind T9 and an editable mosaic](assets/frontier.jpg)](reports/frontier/example/observatory.html)

**[Download the interactive observatory](https://github.com/proofnova/nodera/raw/refs/heads/main/reports/frontier/example/observatory.html)** and open the saved HTML file in your browser. Everything runs offline. Select a node, trace its parents, edit the mosaic or play through the generations. The interface and [walkthrough](docs/frontier.md) are in Korean.

To reproduce it locally, use Linux and Python 3.11 or later. This experiment runs with the standard library. No API key is required.

```bash
git clone https://github.com/proofnova/nodera.git
cd nodera
python3 -m nodera frontier --store sqlite --out runs/inventions
python3 -m nodera verify-frontier runs/inventions
```

Open `runs/inventions/observatory.html`. The verifier independently reruns the simulation using the public settings and compares every reported tool and score.

### Does sharing change what a society can build?

Four societies start with the same eight moves and 64 pattern challenges. Each has 96 attempts per generation to combine two moves or previously verified tools. A promising combination must work on three unseen mosaics before it can enter the catalogue. These tests distinguish all 64 source positions.

| What survives each generation | Mean solved in generation 1 | Mean solved in generation 12 | Median longest recipe in generation 12 |
| --- | ---: | ---: | ---: |
| Everyone’s verified tools | 16.34 | **51.84** | 256 moves |
| Only each society’s own tools | 16.34 | 41.38 | 128 moves |
| Only the eight built-in moves | 16.34 | 16.66 | 8 moves |

Across **32 paired starting seeds**, sharing beat local inheritance 28 times and fell behind 4 times. Scores count distinct tasks solved by the tools still available across all societies. The challenge generator builds increasingly complex patterns by composition. Recipe length measures the expanded design, and can exceed the shortest solution. This bounded benchmark cannot establish exponential growth in general intelligence.

[Study results](reports/frontier/study/study.md) · [All 1,152 observations](reports/frontier/study/study.csv) · [Replayable example](reports/frontier/example/frontier.json) · [Verification](docs/acceptance.md)

## How a civilization begins

One agent sees the sky. Another lives by a river. A change in the light usually predicts the water level two turns later. A symbol takes one turn to arrive, leaving the receiver one turn to act. Which symbol means high water?

1. **Dream together.** Two river agents independently imagine possible interpretations using past experience. They compare their mistakes and can propose a shared rule.
2. **Test the idea.** Other agents record predictions before the water level is known. Imagined outcomes never count as evidence. An accepted rule can later be overturned.
3. **Create and inherit.** Agents turn eight real messages into a symbolic work. Future listeners can learn it and make a variation. A new generation starts with fresh agents, up to two tested rules and eight public works.
4. **Check for progress.** A second world starts under the same conditions with an empty archive. Both communities keep learning. Does the inherited knowledge help, and what happens when it goes stale?

## Run the river civilization

The river simulation also needs `libseccomp.so.2` (`libseccomp2` on Debian and Ubuntu). From the same checkout, run the following command.

```bash
python3 -m nodera civilization --seed 42 --generations 4 --shift-at 3 --store sqlite --out runs/origin
```

Open [the example chronicle](reports/civilization/example/chronicle.md) or your own `runs/origin/chronicle.md`. In generation 3, the senders reverse the meanings of their symbols. Both inherited rules score just **2 out of 12**. By turn 42, the community has replaced them. By generation 4, an adaptation of a first-generation work has inspired another variation.

Remove `--shift-at 3` for stable meanings. Use a fresh output directory for each experiment. Press **Ctrl+C** to pause a lineage, then run `python3 -m nodera resume-civilization runs/origin`. Once complete, add two more generations with `python3 -m nodera resume-civilization runs/origin --extend 2`.

### Turn the civilization’s art into a new experiment

```bash
python3 -m nodera frontier --from-civilization runs/origin --store sqlite --out runs/woven
```

The last generation’s eight public works form an 8 × 8 mosaic. Changes between symbols in each row control the movement of that row in one of the eight brushes. This changes both the examples and the problems the next societies face. [Replay the woven example](reports/frontier/heritage/frontier.json).

## What the next generation gained

We ran **128 worlds** across eight starting seeds, four generations, two inheritance conditions and two environments. Each world started with 12 agents and ran for up to 96 turns. The table shows the difference in river prediction accuracy between inheriting and starting fresh, averaged across seeds. The founders in generation 1 have nothing to inherit.

| First 24 turns of each generation | Generation 2 | Generation 3 | Generation 4 |
| --- | ---: | ---: | ---: |
| [Stable meanings](reports/civilization/stable/study.md) | +23.74 pp | +28.55 pp | +29.28 pp |
| [Meanings reversed from generation 3](reports/civilization/shift/study.md) | +23.74 pp | **−10.94 pp** | +29.17 pp |

A positive value means the inheriting group did better, in percentage points. Across all turns of generations 2–4, the mean advantage was **7.44 pp** with stable meanings and **3.82 pp** with the reversal. In the reversal experiment, communities retired 16 inherited rules. The cost of trusting an outdated rule is visible in generation 3.

These are adaptive software agents in a controlled simulation. The environment assigns the senders' alphabets and gives each role preferences. Receivers learn the mappings. Rules and works travel together, so these comparisons cannot separate their effects or establish gains in general intelligence.

[한국어 실험 해설](docs/civilization.md) · [Run the multi-seed study](docs/scaling.md) · [Check the evidence](docs/acceptance.md)

## Explore a single world

```bash
python3 -m nodera t18 --store sqlite --out runs/story
```

The last line should read

```text
turn_limit • 131 turns • 46 spent • 2354 remaining
```

**T18 is a scripted tour of all 13 services.** Eight agents become nine. One agent makes the same mistake twice and leaves a note for its future self. The note arrives once, even after a change of prediction model. Follow the [turn-by-turn story](docs/guide.ko.md) or inspect the [expected summary](reports/t18-summary.json).

Now let the agents choose their own actions.

```bash
python3 -m nodera run --seed 42 --store sqlite --out runs/world
```

Open `runs/world/summary.json` for predictions, actions and costs. The seed fixes the random draws. Use a fresh output path each time or omit `--out` to generate one.

## What can agents do?

| An agent wants to… | Services it can use |
| --- | --- |
| Keep experience across sessions | S01 Sleep · S05 DNA · S10 Future Mail |
| Understand a mistake | S02 Dejavu · S03 Mirror · S08 Blind Spot · S09 Instinct |
| Test a different choice | S04 Time Machine · S06 Dream |
| Compare interpretations or observations | S07 Handshake · S12 Fork Post · S13 One-Symbol World |
| Learn and transform a sequence | S11 Once-Heard Works |

The [single-world policy](nodera/policy.py) tracks changes in prediction accuracy per point spent. It explores randomly 10% of the time. Works are sequences of integers evaluated through prediction. The simulation produces no audio.

## Compare communication in single worlds

This separate experiment uses the original adaptive policy. It has no shared archive or assigned sender alphabets.

```bash
python3 -m nodera experiment --store sqlite --seeds 2 --jobs 2 --out runs/paired
python3 -m nodera status runs/paired
```

Two seeds produce six worlds. Read `runs/paired/report.md` for the comparison. Each seed keeps the same sky and river across three conditions.

| Condition | What changes | Accuracy in the [20-seed study](reports/reference/report.md) |
| --- | --- | ---: |
| `base` | All services are available | 24,996 / 50,566 · **49.43%** |
| `shuffle` | Each delivered symbol gets a random value | 25,711 / 52,134 · **49.32%** |
| `solo` | Five services involving other agents are disabled | 20,349 / 41,024 · **49.60%** |

Did the symbols themselves help? Holding senders and delivery times fixed, the original values yielded **1,068** correct predictions out of 2,148. Shuffling the values yielded **1,069**. A one-hit difference gives no clear evidence of improvement.

[Read the metrics](docs/metrics.md) · [Per-run CSV](reports/reference/comparison.csv) · [Paired differences](reports/reference/deltas.csv)

## Run larger experiments

- **Grow one world** with `--agents`. Single worlds start with 1–1,024 agents (default 8). Civilizations start with 8–1,024 (default 12). Each original agent can branch once and shares its remaining budget with its child.
- **Run more single-world experiments** with `experiment --seeds`. Set `--jobs` to limit concurrent worlds per machine. Use [partitions](docs/scaling.md) to divide seeds across hosts and [merge](docs/merging.md) to check coverage before publishing results.
- **Use shared storage** with [PostgreSQL](docs/postgres.md). Set `NODERA_DATABASE_URL` to select it by default. SQLite keeps each local world in a separate file.

Press **Ctrl+C during `experiment`** to pause the batch. After a pause, these commands show the last saved count and continue with up to four workers.

```bash
python3 -m nodera status runs/paired --json
python3 -m nodera resume-batch runs/paired --jobs 4
```

A single `run` or `t18` treats Ctrl+C as a final safety stop. For an unexpected interruption, use `python3 -m nodera resume runs/world`. A committed turn includes the checkpoint, actions, events and reminders. Completed actions are never replayed during recovery.

## Check the implementation

```bash
python3 -m unittest discover -v
```

[PostgreSQL tests](docs/postgres.md) require a separate test connection. [Verification results](docs/acceptance.md) include the 13-service scenario, interruption tests and 119,106 ordered events compared across SQLite and PostgreSQL in civilization mode. The scale measurements come from a single Linux host.

The action selector runs in a separate process with a Linux syscall filter. Operators can read private records. Keep raw event logs, checkpoints and credentials out of public reports.

[한국어 사용 안내](docs/guide.ko.md) · [개인 도구](docs/personal.md) · [교류와 작품](docs/social.md) · [실험 운영](docs/scaling.md) · [검증 기록](docs/acceptance.md)
