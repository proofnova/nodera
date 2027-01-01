"""Render an offline Korean comparison from the registered programs and verified input counts."""

import argparse
import html
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import blindfold, paired
from nodera.attempt_bounds import _rows
from nodera.comparison import _published
from tools import study_blindfold as study
from tools import study_paired
from tools.apprentice_view import _hash
from tools.build_apprentice_view import LICENSE
from tools.study_induction import _digest, _read, _require
from tools.study_synthesis import ROOT


def _encode(grid):
    return ["".join(map(str, row)) for row in grid] if grid else None


def render(cards, license_text):
    text = Path(__file__).with_name("blindfold_view.html").read_text(encoding="utf-8")
    for kind in ("script", "style"):
        body = text.split("<" + kind + ">", 1)[1].split("</" + kind + ">", 1)[0]
        text = text.replace("@" + kind + "_hash@", _hash(body))
    head, rest = text.split("@cards@")
    middle, tail = rest.split("@license@")
    payload = json.dumps(cards, separators=(",", ":"), ensure_ascii=False)
    return (head + html.escape(payload, quote=False) + middle + html.escape(license_text) + tail).encode()


def build(training, evaluation, arc2, license_path):
    root = ROOT / "reports"
    blindfold.verify(root)
    paired.verify(root)
    visible = {r["task"]: r for r in _rows(root, "paired", _published(root, "paired"))}
    license_bytes = _read(license_path, 32768).replace(b"\r\n", b"\n")
    _require(_digest(license_bytes) == LICENSE, "expected ARC-AGI-2 license")
    _, _, groups = study.src.src.cohort(training, evaluation, arc2)
    bounds = study.src.src.table("bounds", study.src.BOUNDS)
    visits = {(r["task"], int(r["index"])): r for r in bounds if r["split"] == "evaluation"}
    cards = []
    for row in _rows(root, "blindfold", _published(root, "blindfold")):
        name = row["task"]
        task = groups["evaluation"][name]
        queries = [q["input"] for q in task["test"]]
        result = study._predict((row["author"], row["label"], task["train"], queries))
        actual = study._score(row["author"], row["label"], name, result, task)
        _require({k: str(v) for k, v in actual.items()} == row, "changed prediction")
        later = study_paired._predict((row["author"], row["label"], task["train"], queries))
        replay = study._score(row["author"], row["label"], name, later, task)
        _require({k: str(v) for k, v in replay.items()} == visible[name], "changed paired prediction")
        tests = []
        for i, q in enumerate(task["test"]):
            entry = visits[name, i]
            tests.append(
                dict(
                    input=_encode(q["input"]),
                    output=_encode(q["output"]),
                    visible=_encode(later["answers"][i][1]) if later["answers"] else None,
                    prediction=_encode(result["answers"][i][1]) if result["answers"] else None,
                    **{key: int(entry[key]) for key in ("visits", "empty", "lower", "upper")},
                )
            )
        cards.append(
            dict(
                id=row["label"],
                name=name[:-5],
                author=row["author"].upper(),
                visibleFit=int(visible[name]["fit"]),
                visibleSolved=int(visible[name]["first"]),
                status=row["status"],
                fit=int(row["fit"]),
                solved=int(row["first"]),
                tests=tests,
                demo={k: _encode(task["train"][0][k]) for k in ("input", "output")},
            )
        )
    return render(cards, license_bytes.decode("utf-8"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("training", "evaluation", "arc2", "license"):
        p.add_argument("--" + key, type=Path, required=True)
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    a = p.parse_args()
    data = build(a.training, a.evaluation, a.arc2, a.license)
    if a.out:
        with a.out.open("xb") as fp:
            fp.write(data)
    else:
        _require(data == _read(a.check, 1 << 20).replace(b"\r\n", b"\n"), "changed page")
    print("verified" if a.check else "generated", _digest(data))


if __name__ == "__main__":
    main()
