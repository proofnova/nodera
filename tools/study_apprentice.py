"""Replay the written teaching chain on every previously missed task, with targets withheld."""

import argparse
import csv
import io
import json
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from multiprocessing import get_context
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import apprentice
from tools import apprentice_packets as src
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT

PLAN = "1f33555edca5a6d16373da2d01a0ace0dd4a97f3"
LESSONS = "87b1afe5e49eca113b515a68a84648eb33520460"
PROGRAMS = "db275b9e466dc21b52b451acb902edbf80c0b4b6"
PINS = {
    "tools/apprentice_packets.py": "a98d13872ebc5c34b7e531492b9140be00a4290f7aa050031cb6f1e7521b7246",
    "nodera/apprentice.py": "b060ae2d31b3d7a9d6935a2a8c665b62d41ca8a75f6cd258e75d942a68e65eea",
    "nodera/reader_a.py": "ad46e4b92081bbe715156261258fe8a597e9b4db6decfdeae99ffe23edc6b84d",
    "nodera/reader_b.py": "bfbdfd658944fb11ace032ad8cb396635803fa1f8f79ebb5c849f3e94877e2b2",
    "nodera/reader_c.py": "fdf52ae0e9d1ca1f5eea8aa683aad3cdc74242224f27af0cfb58d402a71d6942",
    "nodera/lessons/a.json": "0ea737a89a7a6b37b3657e5c66676aadf57ed834b1fac8614b7ba7378ce7d288",
    "nodera/lessons/b.json": "cf4dde2415c8568056d23e840078d64b90d97550a2ba2345066442bc46b101dd",
    "nodera/lessons/c.json": "a2555940f1d15897fef079d6ac9178d80f8e244797fd9f1945198c8e9b082aa8",
}
PACKETS = {
    "a": "7317443d6d9730e2675c88a4d20ad61d8529c129e0c46d974d6bf00e2c0d37d2",
    "b": "1d47e5be8386b88dd54360bd9bc81552de27c59ab5f3d22e7e793c11ea99d1a4",
    "c": "8683ab8fa281482579d36983d872cecfa7c67eb85aa7c5b62f7bb7b645a8ec31",
}


def _verify(groups):
    for name, sha in PINS.items():
        _require(_digest(_read(ROOT / name, 1 << 20).replace(b"\r\n", b"\n")) == sha, "source changed")
    labels = [f"{i:02}" for i in range(1, 31)]
    _require(list(apprentice.RULES) == list(apprentice.lessons()) == labels, "missing lesson")
    for name, packet in src.packets(groups).items():
        raw = (json.dumps(packet, separators=(",", ":")) + "\n").encode("ascii")
        _require(_digest(raw) == PACKETS[name], "packet changed")


def _predict(request):
    return apprentice.predict(*request)


def _result(row, targets):
    if row["gate"] != "fit":
        return "demo_" + row["gate"]
    for (status, output), target in zip(row["answers"], targets, strict=True):
        if output != target:
            return "query_" + ("wrong" if output is not None else status)
    return "solved"


def _score(split, name, label, record, targets):
    control = f"{(int(label) + 1) % 30 + 1:02}" if label else ""
    actual = _result(record[label], targets) if label else ""
    rotated = _result(record[control], targets) if label else ""
    choices = [list(apprentice.ranked(record, i)) for i in range(len(targets))]
    ranks = [
        next((i for i, (_, pred) in enumerate(opts, 1) if pred == g), 0)
        for opts, g in zip(choices, targets, strict=True)
    ]
    statuses = Counter()
    for item in record.values():
        statuses[item["gate"]] += 1
        statuses.update(key for key, _ in item["answers"])
    return dict(
        split=split,
        task=name,
        inputs=len(targets),
        lesson=label,
        teacher=src.PACKETS[(int(label) - 1) % 3] if label else "",
        assigned_status=actual,
        rotated_lesson=control,
        rotated_status=rotated,
        demo_fit=int(bool(label) and record[label]["gate"] == "fit"),
        taught=int(actual == "solved"),
        control=int(rotated == "solved"),
        matches=statuses["fit"],
        errors=statuses["error"],
        invalid=statuses["invalid"],
        abstentions=statuses["abstain"],
        covered=int(all(choices)),
        first=int(all(r == 1 for r in ranks)),
        three=int(all(ranks)),
        first_rules="|".join(opts[0][0] if opts else "-" for opts in choices),
        ranks="|".join(map(str, ranks)),
        predictions_sha256=_digest(json.dumps(record, sort_keys=True, separators=(",", ":")).encode("ascii")),
    )


def _block(rows):
    return dict(tasks=len(rows), **{k: sum(r[k] for r in rows) for k, v in rows[0].items() if type(v) is int})


def generate(training, evaluation, arc2, jobs):
    _require(1 <= jobs <= 16, "expected 1..16 workers")
    groups = src.sources(training, evaluation, arc2)
    _verify(groups)
    labels = {name: k for k, name in src.assignment(groups).items()}
    tasks = [(s, n, t) for s, g in groups.items() for n, t in g.items()]
    requests = [
        ([(p["input"], p["output"]) for p in t["train"]], [q["input"] for q in t["test"]])
        for _, _, t in tasks
    ]
    # Spawn clean workers. No target, task name or lesson assignment is sent to them.
    with ProcessPoolExecutor(max_workers=jobs, mp_context=get_context("spawn")) as pool:
        records = list(pool.map(_predict, requests, chunksize=3))
    rows = []
    for (split, name, task), record in zip(tasks, records, strict=True):
        targets = [tuple(map(tuple, q["output"])) for q in task["test"]]
        rows.append(_score(split, name, labels.get(name, ""), record, targets))
    _require(len(rows) == 314 and sum(r["inputs"] for r in rows) == 387, "task set changed")
    blocks = {}
    for split in groups:
        group = [r for r in rows if r["split"] == split]
        blocks[split] = dict(
            selected=_block([r for r in group if r["lesson"]]),
            other=_block([r for r in group if not r["lesson"]]),
        )
    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, fieldnames=rows[0].keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    table = buf.getvalue().encode("ascii")
    summary = dict(
        protocol_commit=PLAN,
        lessons_commit=LESSONS,
        programs_commit=PROGRAMS,
        prior_trials_sha256=src.PRIOR,
        arc2_commit=src.earlier.external.SOURCE,
        sources_sha256=PINS,
        packets_sha256=PACKETS,
        trials_sha256=_digest(table),
        baseline_first=0,
        baseline_three=0,
        criterion_met=all(v["selected"]["taught"] >= 3 for v in blocks.values()),
        transfer_met=all(v["other"]["first"] >= 1 for v in blocks.values()),
        **blocks,
        teachers={k: _block([r for r in rows if r["teacher"] == k]) for k in src.PACKETS},
        assigned_outcomes=dict(sorted(Counter(r["assigned_status"] for r in rows if r["lesson"]).items())),
        scope="Three teachers saw only demonstrations for 30 small public tasks. Three readers saw their words. Other tasks had known prior outcomes. No human comparison or causal treatment estimate.",
    )
    return {"summary.json": (json.dumps(summary, indent=2) + "\n").encode(), "trials.csv": table}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("training", "evaluation", "arc2"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--jobs", type=int, default=4)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.training, args.evaluation, args.arc2, args.jobs)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                _require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as fp:
                    fp.write(raw)
    except (OSError, ValueError, csv.Error) as e:
        parser.error(str(e))
    data = json.loads(files["summary.json"])
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                criterion_met=data["criterion_met"],
                transfer_met=data["transfer_met"],
            )
        )
    )


if __name__ == "__main__":
    main()
