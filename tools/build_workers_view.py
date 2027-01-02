"""Generate an offline paired-results explorer from the two verified IPC studies."""

import argparse
import html
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import batches, workers
from nodera.academy import require
from nodera.comparison import _read
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"


def collect(root):
    """Keep all four observations per problem in the order measured."""
    data = {}
    for name, module in (("batches", batches), ("workers", workers)):
        report = module.verify(root)
        text = _read(root / name / "trials.csv", report["trials_sha256"])
        rows = module.parse(text)
        data[name] = {family: [] for family in module.FAMILIES}
        for index in range(0, len(rows), 4):
            group = rows[index : index + 4]
            family, seed = group[0]["family"], group[0]["seed"]
            require(all(r["seed"] == seed and not r["miss"] for r in group))
            runs = [
                dict(
                    run=int(r["run"]),
                    ledger=r["arm"] == "ledger",
                    ns=r["elapsed_ns"],
                    proposals=r["proposals"],
                    requests=r["requests"],
                    bytes=r["request_bytes"] + r["reply_bytes"],
                    solved=int(r["cumulative"].split("|")[-1]),
                )
                for r in group
            ]
            data[name][family].append(dict(seed=seed, runs=runs))
    return data


def render(root=ROOT):
    template = Path(__file__).with_name("workers_view.html").read_text(encoding="utf-8")
    for kind in ("script", "style"):
        content = template.split("<" + kind + ">")[1].split("</" + kind + ">")[0]
        template = template.replace("@" + kind + "@", _hash(content))
    payload = html.escape(json.dumps(collect(root), separators=(",", ":")), quote=False)
    return template.replace("@records@", payload).encode("utf-8")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path)
    mode.add_argument("--check", type=Path)
    args = parser.parse_args(argv)
    try:
        raw = render()
        if args.out:
            with args.out.open("xb") as stream:
                stream.write(raw)
        else:
            require(args.check.read_bytes().replace(b"\r\n", b"\n") == raw, "worker explorer changed")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print("generated" if args.out else "verified", len(raw))
    return 0


if __name__ == "__main__":
    main()
