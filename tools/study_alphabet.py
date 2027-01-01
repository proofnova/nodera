"""Replay the frozen Alphabet Arithmetic study offline and emit only group statistics."""

import argparse
import hashlib
import io
import json
import re
import zipfile
from collections import Counter
from fractions import Fraction
from pathlib import Path
from string import ascii_uppercase
from typing import NamedTuple

PROTOCOL = "746d93b5df5cdd8642ff63af9df188f146ca4338"
SOURCE = "https://doi.org/10.5281/zenodo.3935999"
ARCHIVE = "dcde3b8280634aabdb190db9f50bb387b4e2e2136cbaa2088071af6d5b593d1e"
SIZE = 1_406_315
TASK = "acb883e3ee2a87e88f5838e92f9440cc69d4c58223fb662cf90a5c1a35b1f74a"
PREFIX = "richarddmorey-alphabetArithmetic-44e5229/"
VIEWS = ("all", "first", "later", "valid")
ROW = re.compile(
    r"sub([0-9]{3}) sex([01]) trl([0-9]{3}) let([1-8]) add([1-5]) sum([0-9]{3}) "
    r"id([0-9]{4}) tru([01]) isr([01]) ([0-9]{4}) rsp(0|1|11) ([01]) (-?[0-9]{4,5})"
)


def solve(display):
    """The entire baseline. Walk forward in the alphabet, one letter at a time."""
    if not isinstance(display, str) or not re.fullmatch(r"[A-H]\+[1-5]=[A-N]", display):
        raise ValueError("invalid displayed equation")
    letter = display[0]
    for _ in range(int(display[2])):
        letter = ascii_uppercase[ascii_uppercase.index(letter) + 1]
    return letter == display[4]


class Trial(NamedTuple):
    subject: int
    sex: int
    index: int
    start: int
    addend: int
    proposed: int
    stimulus: int
    label: int
    repeated: int
    occurrence: int
    response: int
    correct: int
    ms: int

    def display(self):
        return f"{ascii_uppercase[self.start - 1]}+{self.addend}={ascii_uppercase[self.proposed - 1]}"


def parse(raw):
    rows = []
    for line in raw.decode("ascii").splitlines():
        fields = ROW.fullmatch(line)
        if fields is None:
            raise ValueError("missing or malformed observation")
        trial = Trial(*map(int, fields.groups()))
        if not 1 <= trial.proposed <= 14 or trial.index != len(rows):
            raise ValueError("invalid display or trial order")
        rows.append(trial)
    if len(rows) != 310 or len({(r.subject, r.sex) for r in rows}) != 1:
        raise ValueError("expected a complete session")
    return tuple(rows)


def sessions(path):
    path = Path(path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("expected a regular archive")
    with path.open("rb") as stream:
        raw = stream.read(SIZE + 1)
    if len(raw) != SIZE or hashlib.sha256(raw).hexdigest() != ARCHIVE:
        raise ValueError("expected the preregistered Zenodo archive")
    # Authenticate the exact bytes before opening any member. Never extract files or execute task code.
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        if hashlib.sha256(z.read(PREFIX + "task_code/AA4A.C")).hexdigest() != TASK:
            raise ValueError("task source changed")
        files = [f for f in z.infolist() if f.filename.startswith(PREFIX + "data/") and not f.is_dir()]
        if len(files) != 91:
            raise ValueError("unexpected dataset layout")
        return tuple(parse(z.read(f)) for f in files)


def score(rows, predictions, flags):
    """Audit stimulus design and answer fields only after the last prediction has been made."""
    seen = Counter()
    repeats = set()
    strata = Counter()
    counts = {name: [0, 0, 0] for name in VIEWS}
    for r, guess in zip(rows, predictions, strict=True):
        # The task lays out 40 equations at each of offsets -1, 0 and +1.
        offset = r.proposed - (r.start + r.addend)
        item = 40 * (offset + 1) + 5 * (r.start - 1) + (r.addend - 1)
        if not 0 <= item < 120 or r.stimulus != item:
            raise ValueError("inconsistent stimulus")
        seen[item] += 1
        if seen[item] == 1 and r.repeated:
            repeats.add(item)
            strata[r.addend, offset == 0] += 1
        if seen[item] != r.occurrence or (item in repeats) != r.repeated:
            raise ValueError("inconsistent repetition history")
        truth = r.start + r.addend == r.proposed
        human = r.response == truth
        if truth != r.label or human != r.correct:
            raise ValueError("source answer audit failed")
        if type(guess) is not bool:
            raise ValueError("invalid prediction")
        valid = r.response != 11 and r.ms >= 200
        flags["invalid_key"] += r.response == 11
        flags["negative_ms"] += r.ms < 0
        flags["under_200ms_nonnegative"] += 0 <= r.ms < 200
        flags["excluded_from_valid"] += not valid
        views = ["all", "first" if seen[item] == 1 else "later"]
        if valid:
            views.append("valid")
        for name in views:
            counts[name][0] += 1
            counts[name][1] += guess == truth
            counts[name][2] += human
    expected = {(digit, truth): 1 for digit in range(1, 6) for truth in (False, True)}
    if strata != expected or any(seen[i] != (20 if i in repeats else 1) for i in range(120)):
        raise ValueError("unexpected item frequencies")
    return counts


def _comparison(a, b):
    return "higher" if a > b else "lower" if a < b else "tied"


def summarize(counts):
    if not counts or any(n <= 0 for n, m, h in counts):
        raise ValueError("empty matched view")
    machine = [Fraction(m, n) for n, m, h in counts]
    people = [Fraction(h, n) for n, m, h in counts]
    mean_m, mean_h = sum(machine) / len(counts), sum(people) / len(counts)
    best = max(people)
    pairs = Counter(_comparison(m, h) for m, h in zip(machine, people, strict=True))
    return dict(
        rows=sum(n for n, m, h in counts),
        machine_correct=sum(m for n, m, h in counts),
        human_correct=sum(h for n, m, h in counts),
        machine_mean_pct=round(float(100 * mean_m), 6),
        human_mean_pct=round(float(100 * mean_h), 6),
        gap_pp=round(float(100 * (mean_m - mean_h)), 6),
        vs_mean=_comparison(mean_m, mean_h),
        best_human_pct=round(float(100 * best), 6),
        vs_best=_comparison(mean_m, best),
        wins=pairs["higher"],
        ties=pairs["tied"],
        losses=pairs["lower"],
        humans_at_ceiling=people.count(1),
    )


def study(path):
    groups = sessions(path)
    if len(groups) != 91 or len({rows[0].subject for rows in groups}) != 91:
        raise ValueError("expected 91 distinct completers")
    # No labels, trials or person identifiers are passed into the decision rule.
    predictions = tuple(tuple(solve(r.display()) for r in rows) for rows in groups)
    flags = Counter()
    counts = [score(rows, predicted, flags) for rows, predicted in zip(groups, predictions, strict=True)]
    views = {name: summarize([record[name] for record in counts]) for name in VIEWS}
    return dict(
        schema_version=1,
        protocol_commit=PROTOCOL,
        source=SOURCE,
        archive_sha256=ARCHIVE,
        task_sha256=TASK,
        participants=len(groups),
        distinct_equations=120,
        criterion_met=views["all"]["vs_mean"] == "higher",
        timing_and_keys=dict(flags),
        views=views,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--out", type=Path, help="create a new aggregate JSON file")
    mode.add_argument("--check", type=Path, help="replay and compare with an existing aggregate JSON file")
    args = parser.parse_args()
    try:
        result = json.dumps(study(args.archive), indent=2, sort_keys=True) + "\n"
        if args.check:
            if args.check.stat().st_size > 65536 or args.check.read_text(encoding="utf-8") != result:
                raise ValueError("aggregate differs from replay")
        elif args.out:
            args.out.parent.mkdir(parents=True, exist_ok=True)
            with args.out.open("x", encoding="utf-8", newline="\n") as file:
                file.write(result)
    except (ValueError, OSError, zipfile.BadZipFile) as exc:
        parser.error(str(exc))
    print(result, end="")


if __name__ == "__main__":
    main()
