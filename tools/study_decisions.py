"""Rebuild the six-item decisions and published behavioral comparison from pinned input files."""

import argparse
import csv
import hashlib
import io
import json
import platform
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from time import perf_counter_ns
from urllib.request import urlopen

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import decisions as d
from nodera.academy import require, save
from nodera.comparison import _read

ITEMS_URL = "https://raw.githubusercontent.com/jpfranco123/KS-Decision-T2/2fa3fda345efe59730bd4283961c220164c5583b/Assets/DATAinf/Input/KPInstances/"
EVENTS_URL = (
    "https://raw.githubusercontent.com/OpenNeuroDatasets/ds005427/cdbbdc26a401a3870ae37d14df878d36cab616d0/"
)
PROGRAM = Path(d.allocation_choice.__file__)
INPUTS = [f"i{i}.txt" for i in range(1, 57)]
EVENTS = [
    f"sub-{p:02}/func/sub-{p:02}_task-ksdp_run-{r:02}_events.tsv" for p in range(1, 21) for r in range(1, 8)
]


def load(directory, base, names, digest):
    def fetch(name):
        if directory is None:
            with urlopen(base + name, timeout=20) as response:
                raw = response.read(65537)
        else:
            path = directory / name
            require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 65536)
            raw = path.read_bytes()
        require(0 < len(raw) <= 65536, "unexpected archive size")
        return raw

    with ThreadPoolExecutor(max_workers=6) as pool:
        data = dict(zip(names, pool.map(fetch, names), strict=True))
    lines = "".join(f"{name} {hashlib.sha256(data[name]).hexdigest()}\n" for name in sorted(data))
    require(hashlib.sha256(lines.encode("ascii")).hexdigest() == digest, "source files differ")
    return [data[name].decode("utf-8") for name in names]


def prompt(text):
    pairs = dict(line.split(":", 1) for line in text.splitlines() if line)
    task = dict(
        weights=json.loads(pairs["weights"]),
        values=json.loads(pairs["values"]),
        capacity=int(pairs["capacity"]),
        target=int(pairs["profit"]),
    )
    return task, pairs["problemID"], pairs["solution"]


def trial(task):
    start = perf_counter_ns()
    message = json.dumps({k: task[k] for k in d.FIELDS}, separators=(",", ":")).encode("ascii")
    try:
        child = subprocess.run(
            [sys.executable, "-I", "-S", "-B", str(PROGRAM)],
            input=message,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=d.DEADLINE / 1e9,
            check=False,
        )
        reply = child.stdout.strip()
        answer = reply.decode("ascii") if child.returncode == 0 and reply in (b"yes", b"no") else "invalid"
    except subprocess.TimeoutExpired:
        answer = "timeout"
    return answer, perf_counter_ns() - start


def score(tasks, predictions, tables, environment):
    require(len(tasks) == len(predictions) == 56 and len(tables) == 140)
    # Only aggregate counts and the histogram of scores leave this function.
    counters = [Counter() for _ in tasks]
    difficulty = {}
    people = {k: [] for k in d.GROUPS}
    keys = [d.key(**task) for task, _, _ in tasks]
    for p in range(20):
        scores = Counter()
        seen = set()
        for text in tables[p * 7 : p * 7 + 7]:
            records = [
                r
                for r in csv.DictReader(io.StringIO(text), delimiter="\t", strict=True)
                if r["trial_type"] == "response_screen"
            ]
            require(len(records) == 8, "expected eight responses per run")
            for row in records:
                i = int(row["instance_number"]) - 1
                require(0 <= i < 56 and i not in seen, "unexpected or repeated item")
                seen.add(i)
                task, code, correct = tasks[i]
                require(code == row["instance_id"])
                require(all("".join(map(str, task[k])) == row[k] for k in ("weights", "values")))
                require(
                    (task["capacity"], task["target"])
                    == (int(row["target_capacity"]), int(row["target_profit"]))
                )
                group = row["instance_complexity"]
                require(
                    group in ("low", "high") and difficulty.setdefault(i, group) == group,
                    "changed difficulty",
                )
                require(
                    row["solution"] == keys[i] and correct == str(int(keys[i] == "yes")), "answer keys differ"
                )
                choice = row["response_type"]
                if choice not in ("yes", "no"):
                    choice = "missing"
                hit = choice == keys[i]
                if choice != "missing":
                    require(
                        row["response_correct"] == ("correct" if hit else "incorrect"),
                        "response coding mismatch",
                    )
                counters[i][choice] += 1
                scores[group] += hit
                scores["all"] += hit
        require(len(seen) == 56)
        for name in d.GROUPS:
            people[name].append(scores[name])
    histograms = {k: [people[k].count(i) for i in range(57 if k == "all" else 29)] for k in d.GROUPS}
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(d.COLUMNS)
    for i, (task, _, _) in enumerate(tasks):
        writer.writerow(
            [
                i + 1,
                difficulty[i],
                *("|".join(map(str, task[k])) for k in ("weights", "values")),
                task["capacity"],
                task["target"],
                keys[i],
                *predictions[i],
                *(counters[i][k] for k in ("yes", "no", "missing")),
            ]
        )
    text = out.getvalue()
    return text, d.summarize(text, histograms, environment)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        help="local i1.txt ... i56.txt and sub-XX/func/ event paths, otherwise download",
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="published decisions folder")
    mode.add_argument("--out", type=Path, help="new folder for one independent timing run")
    args = parser.parse_args()
    _read(PROGRAM, d.WORKER)
    tasks = [prompt(s) for s in load(args.source, ITEMS_URL, INPUTS, d.INPUTS)]
    tables = load(args.source, EVENTS_URL, EVENTS, d.EVENTS)
    if args.check:
        require(args.check.name == "decisions", "pass the published decisions folder")
        published = d.verify(args.check.parent)
        stored = _read(args.check / "trials.csv", published["trials_sha256"])
        rows = d.parse(stored)
        predictions = [(r["answer"], r["elapsed_ns"]) for r in rows]
        environment = published["environment"]
    else:
        args.out.mkdir(parents=True, exist_ok=False)
        predictions = [trial(task) for task, _, _ in tasks]
        environment = dict(python=platform.python_version(), os=platform.system(), machine=platform.machine())
    text, report = score(tasks, predictions, tables, environment)
    if args.check:
        require(text == stored and report == published, "published decisions differ from replay")
    else:
        (args.out / "trials.csv").write_bytes(text.encode("ascii"))
        save(args.out / "summary.json", report)
    print(json.dumps({k: report[k] for k in ("criterion_met", "beats_best", "beats_majority")}))


if __name__ == "__main__":
    main()
