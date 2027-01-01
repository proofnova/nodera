"""Recount paired changes on the two new corpora and the separate ConceptARC repeat."""

import csv
import io
import json
import re
from collections import Counter
from pathlib import Path

from . import concepts_audit
from .academy import require
from .comparison import _published, _read

PLAN = "d32254fd13a8fe8ecab65cb16d149655584f69cd"
PRIOR = "b67aa388d0a64994d2f5a1d70354bf199136bd6707c58c7f707de1d9ef7412cd"
SOURCES = {
    "linear": "1e74dc4cb4c58d8160e1fbd0ba638eb745f37147",
    "mini": "792d082c40d496f2f106f63fa7125bb115c8230b",
    "concepts": concepts_audit.SOURCE,
    "arc1": "399030444e0ab0cc8b4e199870fb20b863846f34",
    "arc2": "f3283f727488ad98fe575ea6a5ac981e4a188e49",
}
MANIFESTS = {
    "linear": "b641e1c47ffeb93775a0eb895b7040b7be0f8238f2e7ca4bdc6bb48b851c8c67",
    "mini": "7a79c840fa6953e259a4206057d64120caf69cb5c2230be99ca7f853c1e1f93f",
}
MODES = ("previous", "fallback", "review")
COLUMNS = (
    "split",
    "task",
    "file_sha256",
    "prompt_sha256",
    "demos",
    "inputs",
    "previous_ranks",
    "previous_candidates_sha256",
    *MODES,
    *(name + "_sha256" for name in MODES),
)
HEX = re.compile("[0-9a-f]{64}")
SCOPE = (
    "Complete compatible linear and miniature tasks, each compared separately. "
    "Long rows have no comparator. ConceptARC is a repeat. No human comparison."
)


def metadata(commit, pins):
    require(re.fullmatch("[0-9a-f]{40}", commit), "expected full program commit")
    require(
        set(pins) == {"nodera/deliberate.py", "nodera/strips.py"}
        and all(HEX.fullmatch(v) for v in pins.values())
    )
    return dict(
        protocol_commit=PLAN,
        programs_commit=commit,
        sources_sha256=pins,
        source_commits=SOURCES,
        manifests_sha256=MANIFESTS,
        prior_trials_sha256=PRIOR,
        scope=SCOPE,
    )


def prior_rows(root):
    return concepts_audit._rows(Path(root), "concepts", PRIOR)[:160]


def _answers(row, prior):
    n = 3 if prior else 1
    require(row["inputs"] == str(n))
    scores = [row[k].split("|") for k in MODES]
    hashes = [row[k + "_sha256"].split("|") for k in MODES]
    require(all(len(values) == n for values in scores + hashes), "missing fold")
    for i, (states, digests) in enumerate(
        zip(zip(*scores, strict=True), zip(*hashes, strict=True), strict=True)
    ):
        for k, (status, sha) in enumerate(zip(states, digests, strict=True)):
            if row["split"] == "long" and k < 2:
                require((status, sha) == ("na", "-"), "long rows have no baseline")
                continue
            require(status in ("hit", "miss", "invalid", "abstain"))
            require(sha == "-" if status == "abstain" else HEX.fullmatch(sha))
            for j in range(k):
                if states[j] == "na":
                    continue
                if digests[j] == sha:
                    require(states[j] == status, "same answer with conflicting scores")
                if states[j] == status == "hit":
                    require(digests[j] == sha, "two different correct grids")
        if states[0] not in ("abstain", "na"):
            require(digests[0] == digests[1], "fallback changed a previous answer")
        if prior:
            rank, count = prior["ranks"].split("|")[i], prior["counts"].split("|")[i]
            require(states[0] == ("hit" if rank == "1" else "abstain" if count == "0" else "miss"))
    return scores, hashes


def _block(group, comparable=True):
    def counts(index):
        statuses = [scores[index] for scores, _ in group]
        return dict(
            solved=sum(set(row) == {"hit"} for row in statuses),
            hits=sum(row.count("hit") for row in statuses),
            abstentions=sum(row.count("abstain") for row in statuses),
            invalid=sum(row.count("invalid") for row in statuses),
        )

    def changes(index):
        totals = dict(changed=0, gained=0, lost=0, gained_inputs=0, lost_inputs=0)
        for scores, hashes in group:
            old, new = scores[index], scores[2]
            before, after = set(old) == {"hit"}, set(new) == {"hit"}
            totals["gained"] += after and not before
            totals["lost"] += before and not after
            for a, b, left, right in zip(old, new, hashes[index], hashes[2], strict=True):
                totals["changed"] += left != right
                totals["gained_inputs"] += b == "hit" and a != "hit"
                totals["lost_inputs"] += a == "hit" and b != "hit"
        return totals

    result = dict(tasks=len(group), inputs=sum(len(scores[2]) for scores, _ in group), review=counts(2))
    if comparable:
        result.update(previous=counts(0), fallback=counts(1), vs_previous=changes(0), vs_fallback=changes(1))
    return result


def summarize(rows, prior):
    require(len(rows) == 1210 and len(prior) == 160, "incomplete study")
    cohorts = {name: [] for name in ("linear", "long", "mini", "concepts")}
    groups = {}
    prompts = set()
    for i, row in enumerate(rows):
        require(tuple(row) == COLUMNS and all(type(v) is str for v in row.values()))
        split = row["split"]
        require(row["task"] == str(i + 1) and HEX.fullmatch(row["file_sha256"]))
        key = row["prompt_sha256"]
        require(HEX.fullmatch(key) and key not in prompts, "changed or duplicate prompt")
        prompts.add(key)
        ref = prior[i - 1050] if i >= 1050 else None
        if ref:
            require(
                split == "concepts"
                and all(row[k] == ref[k] for k in ("file_sha256", "prompt_sha256", "demos"))
            )
            require(
                row["previous_ranks"] == ref["ranks"]
                and row["previous_candidates_sha256"] == ref["predictions_sha256"],
                "previous rankings changed",
            )
        else:
            require(row["previous_ranks"] == row["previous_candidates_sha256"] == "-")
            if i < 901:
                require(split in ("linear", "long") and row["demos"] == "3")
            else:
                require(split == "mini")
        item = _answers(row, ref)
        cohorts[split].append(item)
        if ref:
            groups.setdefault(ref["group"], []).append(item)
    require([len(g) for g in cohorts.values()] == [615, 286, 149, 160])
    require(
        Counter(r["demos"] for r in rows[901:1050])
        == {"2": 5, "3": 82, "4": 46, "5": 11, "6": 3, "7": 1, "8": 1}
    )
    require(len(groups) == 16 and all(len(g) == 10 for g in groups.values()))
    totals = {k: _block(v, k != "long") for k, v in cohorts.items()}
    by_group = {k: _block(v) for k, v in groups.items()}
    gained = [k for k, v in by_group.items() if v["vs_previous"]["gained"]]
    delta = totals["concepts"]["vs_previous"]
    return dict(
        criterion_met=all(
            totals[k]["review"]["hits"] > totals[k]["fallback"]["hits"] for k in ("linear", "mini")
        ),
        repeat_met=delta["gained"] - delta["lost"] >= 3 and len(gained) >= 2 and not delta["lost_inputs"],
        **totals,
        gained_groups=gained,
        groups=by_group,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "deliberate")
    raw = _read(root / "deliberate" / "trials.csv", report["trials_sha256"])
    reader = csv.DictReader(io.StringIO(raw), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS)
    result = summarize(list(reader), prior_rows(root))
    expected = dict(
        **metadata(report["programs_commit"], report["sources_sha256"]),
        **result,
        trials_sha256=report["trials_sha256"],
    )
    require(json.dumps(expected, sort_keys=True) == json.dumps(report, sort_keys=True), "changed study")
    return result
