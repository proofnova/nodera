"""Build the self-contained geometric explanation from checked public routes."""

import argparse
import html
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import optimality
from nodera.academy import loads, require
from nodera.comparison import _published, _read
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"


def render(root):
    proof = optimality.verify(root)
    info = _published(root, "tours")
    require(proof["checked"] == 6 and proof["strict_wins_at_most"] == 2)
    rows = loads(_read(root / "tours/routes.json", info["routes_sha256"]))
    cases = []
    for row, cert in zip(rows, proof["certificates"], strict=True):
        require(cert["nearest"] == 30 and cert["step"] == 60 and cert["bridge"] == 60)
        require(cert["crossings"] == 5 and cert["length"] == 6060)
        cases.append(dict(sites=row["sites"], order=row["order"], bound=row["lower_bound"], **cert))
    template = Path(__file__).with_name("tour_view.html").read_text(encoding="utf-8")
    for kind in ("script", "style"):
        content = template.split("<" + kind + ">")[1].split("</" + kind + ">")[0]
        template = template.replace("@" + kind + "@", _hash(content))
    payload = html.escape(json.dumps(cases, separators=(",", ":")), quote=False)
    return template.replace("@cases@", payload).encode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args()
    raw = render(ROOT)
    if args.out:
        with args.out.open("xb") as stream:
            stream.write(raw)
    else:
        require(args.check.read_bytes().replace(b"\r\n", b"\n") == raw, "page changed")
    print("verified" if args.check else "generated", len(raw))
