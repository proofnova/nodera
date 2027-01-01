"""Replay leave-one-input-out text synthesis on the pinned SyGuS 2019 Euphony files."""

import argparse
import csv
import json
import re
import sys
from collections import Counter
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import strings_audit as audit
from nodera.academy import require
from tools.study_generalization import digest, publish
from tools.study_induction import _digest, _read

ROOT = Path(__file__).resolve().parents[1]
PROGRAM_SHA = "9bc440ef5fa0f4809831929be34ade086de64cc6f4526a9a58452cb4b7e03c4e"
TYPES = {
    "SS": 54,
    "SIS": 9,
    "SSS": 7,
    "SI": 7,
    "SSSS": 5,
    "SSI": 4,
    "SB": 4,
    "SSSSB": 4,
    "SSB": 3,
    "IS": 1,
    "SII": 1,
    "SSII": 1,
}
# The pinned track uses only plain ASCII strings, nonnegative integers and booleans.
_LITERAL = r'(?:"[^"\\]*"|[0-9]+|true|false)'
_EQUALITY = re.compile(rf"\(constraint \(= \(f ({_LITERAL}(?: {_LITERAL}){{0,3}})\) ({_LITERAL})\)\)")


def _literal(token):
    if token.startswith('"'):
        return token[1:-1]
    if token in ("true", "false"):
        return token == "true"
    return int(token)


def _parse(raw):
    """Extract ground equalities without evaluating any source expressions."""
    pairs = {}
    count = 0
    signature = None
    for line in raw.splitlines():
        if not line.lstrip().startswith(b"(constraint"):
            continue
        match = _EQUALITY.fullmatch(line.decode("ascii"))
        require(match is not None, "expected one literal equality per line")
        args = tuple(_literal(token) for token in re.findall(_LITERAL, match[1]))
        value = _literal(match[2])
        types = "".join({str: "S", int: "I", bool: "B"}[type(v)] for v in (*args, value))
        require(signature is None or types == signature, "inconsistent example types")
        signature = types
        require(args not in pairs or value == pairs[args], "conflicting outputs")
        pairs[args] = value
        count += 1
    require(2 <= len(pairs) <= 16 and signature in TYPES, "invalid task shape")
    return list(pairs.items()), signature, count


def load_tasks(directory):
    require(directory.is_dir() and not directory.is_symlink(), "expected the original Euphony directory")
    paths = sorted(directory.glob("*.sl"))
    require(len(paths) == 100 and all(p.is_file() and not p.is_symlink() for p in paths))
    files = [_read(p, 2048) for p in paths]
    manifest = "".join(f"{_digest(raw)}  {p.name}\n" for p, raw in zip(paths, files, strict=True))
    require(_digest(manifest.encode("ascii")) == audit.MANIFEST, "source manifest mismatch")
    tasks, signatures, counts = zip(*(_parse(raw) for raw in files), strict=True)
    require(Counter(signatures) == TYPES and sum(counts) == 362, "source census changed")
    require(Counter(map(len, tasks)) == audit.SIZES)
    require(len({digest(sorted(task)) for task in tasks}) == 100, "duplicate task")
    return tasks


def predict(demos, query):
    from nodera.text_rules import compare

    return compare(demos, query)


def _fold(task, index):
    query = task[index][0]
    old, new = predict(task[:index] + task[index + 1 :], query)
    for entry in (old, new):
        if entry is not None:
            require(type(entry) is dict and entry.keys() == {"rule", "output"})
            require(
                type(entry["rule"]) is str and entry["rule"] and type(entry["output"]) in (str, int, bool)
            )
    require(old is None or (old == new and type(old["output"]) is type(new["output"])), "changed proposal")
    return old, new


def _status(entry, target):
    if entry is None:
        return "abstain"
    value = entry["output"]
    return "hit" if type(value) is type(target) and value == target else "miss"


def trials(tasks):
    # A fold sees only the other pairs and one input. Finish prediction before any grading.
    predictions = [[_fold(task, i) for i in range(len(task))] for task in tasks]
    rows = []
    for i, (task, proposals) in enumerate(zip(tasks, predictions, strict=True), 1):
        row = dict(task=str(i), inputs=str(len(task)))
        for mode, choices in zip(("elementary", "full"), zip(*proposals, strict=True), strict=True):
            row[mode] = "|".join(
                _status(answer, target) for answer, (_, target) in zip(choices, task, strict=True)
            )
        row["predictions_sha256"] = digest(proposals)
        rows.append(row)
    return rows


def generate(directory, programs_commit):
    meta = audit.metadata(programs_commit, PROGRAM_SHA)
    source = ROOT / "nodera" / "text_rules.py"
    require(not source.is_symlink() and source.is_file())
    require(_digest(_read(source, 1 << 20).replace(b"\r\n", b"\n")) == PROGRAM_SHA, "text learner changed")
    rows = trials(load_tasks(directory))
    return publish(rows, meta | audit.summarize(rows))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True)
    parser.add_argument("--programs-commit", required=True)
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--out", type=Path)
    group.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        files = generate(args.data, args.programs_commit)
        if args.out:
            args.out.mkdir(parents=True, exist_ok=False)
        for name, raw in files.items():
            if args.check:
                require(_read(args.check / name, 1 << 20).replace(b"\r\n", b"\n") == raw, f"{name} changed")
            else:
                with (args.out / name).open("xb") as f:
                    f.write(raw)
    except (OSError, ValueError, csv.Error) as exc:
        parser.error(str(exc))
    summary = json.loads(files["summary.json"])
    print(json.dumps({k: summary[k] for k in ("criterion_met", "total", "primary", "one_demo")}))


if __name__ == "__main__":
    main()
