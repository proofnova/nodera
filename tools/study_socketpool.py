"""Measure independent worlds via TCP or check their outcomes without retiming the study."""

import argparse
import csv
import io
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import research, socketpool, sprint
from nodera import socketstudy as study
from nodera.academy import require
from nodera.comparison import _read
from tools import study_elapsed


def check_sources():
    for name, digest in study.SOURCES.items():
        _read(Path(socketpool.__file__).with_name(name), digest)


def reference():
    stream = io.StringIO()
    writer = csv.writer(stream, lineterminator="\n")
    writer.writerow(study.REFERENCE)
    for i, (family, seed) in enumerate(study.TASKS):
        r = sprint.build(family, seed, reference=True)
        writer.writerow((i, family, seed, r["solved"], r["attempts"], research.digest(r)))
    return stream.getvalue()


def run(condition):
    return socketpool.execute(study.TASKS, 8 if condition == "F" else int(condition), condition == "F")


def measure(out):
    check_sources()
    out.mkdir(parents=True, exist_ok=False)
    host = study_elapsed.environment()
    host.pop("workers")
    host.update(transport="IPv4 TCP loopback", hosts=1, coordinator_processes=1)
    with (out / "trials.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=study.COLUMNS, lineterminator="\n")
        writer.writeheader()
        for block, position, condition in study.schedule():
            values = run(condition)
            writer.writerow(dict(round=block, position=position, condition=condition, **values))
            stream.flush()
    actual = reference()
    (out / "reference.csv").write_bytes(actual.encode())
    report = study.report((out / "trials.csv").read_text(), actual, host)
    (out / "summary.json").write_bytes((json.dumps(report, sort_keys=True, indent=2) + "\n").encode())
    return report


def check(folder):
    check_sources()
    require(folder.name == "socketpool", "pass the published reports/socketpool folder")
    saved = study.verify(folder.parent)
    actual = reference()
    require(actual == _read(folder / "reference.csv", saved["reference_sha256"]), "reference mismatch")
    records = list(csv.DictReader(io.StringIO(_read(folder / "trials.csv", saved["trials_sha256"]))))
    for condition, row in zip(study.ORDERS[0], records[:5], strict=True):
        values = run(condition)
        require(all(str(values[k]) == row[k] for k in study.COLUMNS[4:]), "TCP replay mismatch")
    return saved


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new folder for all 15 measurements")
    mode.add_argument("--check", type=Path, help="published reports/socketpool folder")
    args = parser.parse_args()
    report = check(args.check) if args.check else measure(args.out)
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
