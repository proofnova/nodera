"""Sample 24 new public tasks and export nothing but their demonstration pairs."""

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from tools import workshop_packets as src
from tools.study_induction import _digest, _require

PLAN = "686270030858be227465cbb8041e14318464a8ee"
BOUNDS = "acf3b380cc09e7e9c9665f9bc24c251c3b8232899d62504702cc12b301b5dfeb"


def draw(rows):
    groups = defaultdict(list)
    for row in rows:
        if row["split"] == "evaluation" and row["adaptive"] == "":
            groups[row["task"]].append(row)
    eligible = [n for n, g in groups.items() if all(int(r["visits"]) > 0 for r in g)]
    _require(len(eligible) == 74, "unexpected matched population")
    order = sorted(eligible, key=lambda name: (_digest(f"{PLAN}/{name}".encode("ascii")), name))
    return {f"{i + 1:02}": name for i, name in enumerate(order[:24])}


def packets(mapping, group):
    data = {k: {} for k in "abc"}
    for i, (k, n) in enumerate(mapping.items()):
        data["abc"[i % 3]][k] = [{key: p[key] for key in ("input", "output")} for p in group[n]["train"]]
    return {k: (json.dumps(group, separators=(",", ":")) + "\n").encode("ascii") for k, group in data.items()}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("training", "evaluation", "arc2", "out"):
        p.add_argument("--" + k, required=True, type=Path)
    a = p.parse_args()
    _, _, groups = src.cohort(a.training, a.evaluation, a.arc2)
    mapping = draw(src.table("bounds", BOUNDS))
    a.out.mkdir(parents=True, mode=0o700, exist_ok=False)
    for k, raw in packets(mapping, groups["evaluation"]).items():
        with (a.out / (k + ".json")).open("xb") as fp:
            fp.write(raw)
        print(k, len(raw), _digest(raw))


if __name__ == "__main__":
    main()
