"""Audit a peer's search costs against the same early-stopping search run alone."""

import csv
import io
from pathlib import Path

from .academy import require
from .comparison import _published, _read
from .laws import candidates

PROGRAMS = "e69aaf45c244fde192bb9b77ae0f900a0367dc57"
ROLES = ("source", "same", "same_solo", "different", "different_solo")
COLUMNS = (
    "episode",
    "match",
    "mismatch",
    *(role + "_" + metric for role in ROLES for metric in ("probes", "correct", "rule")),
)
ORDER = {"|".join(map(str, p)): i for i, p in enumerate(candidates(2), 1)}


def recount(text):
    reader = csv.DictReader(io.StringIO(text), strict=True)
    require(tuple(reader.fieldnames or ()) == COLUMNS)
    probes = dict.fromkeys(ROLES, 0)
    correct = dict.fromkeys(ROLES, 0)
    donors = accepted = rejected = 0
    for i in range(1, 65):
        r = next(reader, None)
        require(r and None not in r and None not in r.values() and r["episode"] == str(i))
        donor = r["source_rule"]
        for role in ROLES:
            rule = r[role + "_rule"]
            cost, hits = int(r[role + "_probes"]), int(r[role + "_correct"])
            require(rule == "abstained" or rule in ORDER)
            require(0 <= hits <= 8 and (rule != "abstained" or hits == 0))
            expected = ORDER.get(rule, len(ORDER))
            if role in ("same", "different"):
                solo = r[role + "_solo_rule"]
                state = "absent" if donor == "abstained" else ("accepted" if rule == donor else "rejected")
                require(r["match" if role == "same" else "mismatch"] == state)
                if state == "accepted":
                    expected = 1
                else:
                    require(rule == solo and hits == int(r[role + "_solo_correct"]))
                    if state == "rejected" and ORDER[donor] > expected:
                        expected += 1
            require(cost == expected, "cost differs from the fixed search order")
            probes[role] += cost
            correct[role] += hits
        donors += donor != "abstained"
        accepted += r["match"] == "accepted"
        rejected += r["mismatch"] == "rejected"
    require(next(reader, None) is None)
    solo = probes["source"] + probes["same_solo"] + probes["different_solo"]
    assisted = probes["source"] + probes["same"] + probes["different"]
    return dict(
        episodes=64,
        donors=donors,
        reused=accepted,
        rejected=rejected,
        probes=probes,
        correct=correct,
        solo_probes=solo,
        shared_probes=assisted,
        saved_probes=solo - assisted,
        incompatible_overhead=probes["different"] - probes["different_solo"],
        criterion_met=donors == accepted == rejected == 64
        and all(v == 512 for v in correct.values())
        and 5 * assisted <= 4 * solo,
    )


def verify(root):
    root = Path(root)
    report = _published(root, "transmission")
    require(report["programs_commit"] == PROGRAMS)
    result = recount(_read(root / "transmission" / "trials.csv", report["trials_sha256"]))
    require(all(report[k] == v for k, v in result.items()), "inconsistent transfer record")
    return result
