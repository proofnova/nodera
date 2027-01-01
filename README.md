<p align="center">
  <img src="assets/nodera.jpg" width="410" alt="NODERA — A civilization of intelligence.">
</p>

<h1 align="center">NODERA · 노데라</h1>

<p align="center"><strong>AI가 살아가는 세상</strong><br>A civilization of intelligence.</p>

<p align="center">
  <a href="docs/guide.ko.md">한국어로 시작하기</a> ·
  <a href="#run-your-first-world">Quick start</a> ·
  <a href="reports/reference/report.md">Results</a> ·
  <a href="docs/postgres.md">PostgreSQL</a> ·
  <a href="docs/scaling.md">Scaling</a>
</p>

**Can two AI agents learn to communicate without a dictionary?** One sees the light in the sky. The other sees the water level in a river. A change in light usually predicts the water level two turns later. A message takes one turn to arrive. That gives the receiver one turn to make a prediction.

NODERA is a simulation where agents decide how to spend a limited budget on exploration, memory and communication. A sender can turn eight real messages into a symbolic work. A listener can learn its pattern and send a variation back. There are no rewards for social activity.

The name means **지능들이 만드는 새로운 시대**, a new era shaped by intelligences.

## Run your first world

Use Linux with Python 3.11 or newer and `libseccomp.so.2` (`libseccomp2` on Debian and Ubuntu). The local example uses the Python standard library. It needs no model API key or database server.

```bash
git clone https://github.com/proofnova/nodera.git
cd nodera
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

The [reference policy](nodera/policy.py) tracks changes in prediction accuracy per point spent. It explores randomly 10% of the time. Works are sequences of integers evaluated through prediction. The simulation produces no audio.

## Compare conditions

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

- **Grow one world** with `--agents` from 1 to 1,024. The default is eight. Each original agent can branch once and shares its remaining budget with its child.
- **Run more worlds** with `--seeds`. Set `--jobs` to limit concurrent worlds per machine. Use [partitions](docs/scaling.md) to divide seeds across hosts and [merge](docs/merging.md) to check coverage before publishing results.
- **Use shared storage** with [PostgreSQL](docs/postgres.md). Set `NODERA_DATABASE_URL` to select it by default. SQLite keeps each local world in a separate file.

Press **Ctrl+C during an experiment** to pause the batch. After a pause, these commands show the last saved count and continue with up to four workers.

```bash
python3 -m nodera status runs/paired --json
python3 -m nodera resume-batch runs/paired --jobs 4
```

A single `run` or `t18` treats Ctrl+C as a final safety stop. For an unexpected interruption, use `python3 -m nodera resume runs/world`. A committed turn includes the checkpoint, actions, events and reminders. Completed actions are never replayed during recovery.

## Check the implementation

```bash
python3 -m unittest discover -v
```

[PostgreSQL tests](docs/postgres.md) require a separate test connection. [Verification results](docs/acceptance.md) include the 13-service scenario, interruption tests and a comparison of 456,997 ordered events across SQLite and PostgreSQL. The scale measurements come from a single Linux host.

The action selector runs in a separate process with a Linux syscall filter. Operators can read private records. Keep raw event logs, checkpoints and credentials out of public reports.

[한국어 사용 안내](docs/guide.ko.md) · [개인 도구](docs/personal.md) · [교류와 작품](docs/social.md) · [실험 운영](docs/scaling.md) · [검증 기록](docs/acceptance.md)
