"""An offline, paired review pilot with no network, participant names or automatic uploads."""

import base64
import hashlib
import json
import re
from collections import Counter
from fractions import Fraction
from importlib.resources import files
from random import Random

from . import academy, synthesis
from .academy import require

TARGET = 64
PAIRS = 6


def _design(pair, grid):
    """Four spatial rules and two rules that also unify nonzero colors."""
    if pair in (0, 4):
        result = [r[::-1] for r in grid]
    elif pair == 1:
        result = [list(r) for r in zip(*grid[::-1], strict=True)]
    elif pair == 2:
        result = [list(r) for r in zip(*grid, strict=True)]
    elif pair == 3:
        result = [r[::-1] for r in grid[::-1]]
    else:
        result = grid[::-1]
    if pair >= 4:
        ink = 2 if pair == 4 else 1
        result = [[ink if v else 0 for v in row] for row in result]
    return result


def _task(i):
    rng = Random(521749 + i)
    pair = i % PAIRS
    side = 3 + i // PAIRS

    def grid(question):
        cells = [1, 2, 3, 1, 2] + ([4] if question else [])
        cells += [0] * (side * side - len(cells))
        rng.shuffle(cells)
        return [cells[n : n + side] for n in range(0, len(cells), side)]

    demonstrations = [grid(False), grid(False)]
    demos = [(g, _design(pair, g)) for g in demonstrations]
    query = grid(True)
    # Compute the actual program proposal before constructing the answer key and distractors.
    proposal = synthesis.proposals(demos, query)[0]["output"]
    target = _design(pair, query)
    options = [target]
    for value in [proposal, query, *(_design(k, query) for k in range(PAIRS))]:
        if value not in options:
            options.append(value)
        if len(options) == 3:
            break
    require(len(options) == 3, "ambiguous choice set")
    rng.shuffle(options)
    return dict(
        id=f"p{i + 1:02}",
        demos=[dict(input=g, output=t) for g, t in demos],
        query=query,
        choices=options,
        proposal=options.index(proposal),
        correct=options.index(target),
    )


def bank():
    tasks = [_task(i) for i in range(2 * PAIRS)]
    payload = json.dumps(tasks, separators=(",", ":"), sort_keys=True).encode("ascii")
    return dict(version=1, bank=hashlib.sha256(payload).hexdigest(), tasks=tasks)


def render():
    page = files("nodera").joinpath("live.html").read_text(encoding="utf-8")
    for element in ("script", "style"):
        (body,) = re.findall(f"<{element}>(.*?)</{element}>", page, re.DOTALL)
        value = base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()
        page = page.replace(f"__{element.upper()}_HASH__", value)
    data = json.dumps(bank(), sort_keys=True, separators=(",", ":")).replace("<", r"\u003c")
    return page.replace("__DATA__", data)


def assigned(mask, i):
    return bool(mask & (1 << (i % PAIRS))) != (i >= PAIRS)


def _validate(record, design):
    require(
        type(record) is dict
        and record.keys() == {"version", "bank", "session", "mask", "consent", "responses"}
    )
    require(type(record["version"]) is int and record["version"] == 1 and record["bank"] == design["bank"])
    require(
        record["consent"] is True
        and type(record["session"]) is str
        and re.fullmatch("[a-f0-9]{32}", record["session"])
    )
    require(type(record["mask"]) is int and 0 <= record["mask"] < 2**PAIRS)
    answers = record["responses"]
    require(type(answers) is list and len(answers) == 2 * PAIRS)
    for item, task in zip(answers, design["tasks"], strict=True):
        require(type(item) is dict and item.keys() == {"id", "first", "final"} and item["id"] == task["id"])
        require(all(type(item[k]) is int and 0 <= item[k] <= 2 for k in ("first", "final")))


def _tail(differences):
    """One-sided sharp-null randomization test. Swap arms within each matched pair."""
    distribution = Counter({0: 1})
    observed = sum(differences)
    for d in differences:
        if not d:
            continue
        nxt = Counter()
        for score, n in distribution.items():
            nxt[score + d] += n
            nxt[score - d] += n
        distribution = nxt
    return Fraction(
        sum(n for score, n in distribution.items() if score >= observed), sum(distribution.values())
    )


def analyze(records, design):
    require(len(records) <= TARGET, "too many sessions for the registered pilot")
    seen = set()
    for record in records:
        _validate(record, design)
        require(record["session"] not in seen, "duplicate session")
        seen.add(record["session"])
    output = dict(
        bank=design["bank"],
        sessions=len(records),
        required=TARGET,
        status="pending",
        criterion_met=None,
        live_effect_established=False,
        scope="Local files cannot authenticate participants or verify recruitment, consent or randomization.",
    )
    if len(records) < TARGET:
        return output
    arms = [dict(first=0, final=0, corrected=0, lost=0) for _ in range(2)]
    differences = []
    for record in records:
        changes = []
        for i, (answer, task) in enumerate(zip(record["responses"], design["tasks"], strict=True)):
            helped = assigned(record["mask"], i)
            arm = arms[int(helped)]
            a, b = (answer[k] == task["correct"] for k in ("first", "final"))
            arm["first"] += a
            arm["final"] += b
            arm["corrected"] += b > a
            arm["lost"] += b < a
            changes.append((b - a) if helped else (a - b))
        differences.extend(a + b for a, b in zip(changes[:PAIRS], changes[PAIRS:], strict=True))
    p = _tail(differences)
    gap = Fraction(sum(differences), PAIRS * TARGET)
    passed = gap >= Fraction(1, 20) and p <= Fraction(1, 20) and arms[1]["lost"] <= arms[0]["lost"]
    return dict(
        output,
        status="complete_unverified",
        criterion_met=passed,
        review=arms[0],
        advice=arms[1],
        per_arm=PAIRS * TARGET,
        difference=float(gap),
        difference_exact=str(gap),
        randomization_p=float(p),
        randomization_p_exact=str(p),
    )


def summarize(folder):
    require(folder.is_dir() and not folder.is_symlink(), "expected one local session directory")
    records = []
    for path in folder.iterdir():
        require(
            len(records) < TARGET
            and path.suffix == ".json"
            and not path.is_symlink()
            and path.is_file()
            and path.stat().st_size <= 8192,
            "expected at most 64 small JSON files",
        )
        records.append(academy.read(path))
    return analyze(records, bank())


def run(args):
    if args.sessions is not None:
        return summarize(args.sessions)
    page = render()
    if args.check:
        require(
            args.check.is_file()
            and not args.check.is_symlink()
            and args.check.stat().st_size <= 1 << 20
            and args.check.read_text(encoding="utf-8") == page,
            "live study page changed",
        )
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        with args.out.open("x", encoding="utf-8", newline="\n") as fp:
            fp.write(page)
    return dict(status="verified" if args.check else "exported", bank=bank()["bank"], required=TARGET)
