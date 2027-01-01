"""Reproduce the frozen 64-episode test without network access."""

import argparse
import csv
import hashlib
import io
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import transmission
from nodera.academy import require
from tools.transfer_trials import trials

PROTOCOL = "17de897e954f59bc26a3311a17425a4fbb059dd8"
ROOT = Path(__file__).resolve().parents[1]
PINS = {
    "nodera/laws.py": "8fbc56db00fe2cb9d1fa876b0a57778c005260e538647ac5b7e9c318dccbe079",
    "tools/hidden_worlds.py": "21d5c63b473055e6658451e2bcd913e7a41f9d0580949a03c84148152aa9d56e",
    "tools/transfer_trials.py": "16f0b6f788c2a52736a0f81a1fe5887cfb671408466ef55c5978e1a592a3cd7a",
}


def replay():
    for path, digest in PINS.items():
        raw = (ROOT / path).read_bytes().replace(b"\r\n", b"\n")
        require(hashlib.sha256(raw).hexdigest() == digest, "fixed program changed")
    stream = io.StringIO()
    writer = csv.DictWriter(stream, fieldnames=transmission.COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(trials(transmission.PROGRAMS))
    table = stream.getvalue().encode("ascii")
    report = dict(
        protocol_commit=PROTOCOL,
        programs_commit=transmission.PROGRAMS,
        trials_sha256=hashlib.sha256(table).hexdigest(),
        programs_sha256=PINS,
        **transmission.recount(stream.getvalue()),
    )
    return {"trials.csv": table, "summary.json": (json.dumps(report, indent=2) + "\n").encode("ascii")}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--out", type=Path)
    action.add_argument("--check", type=Path)
    args = parser.parse_args()
    files = replay()
    folder = args.check or args.out
    if args.out:
        folder.mkdir(parents=True, exist_ok=False)
    else:
        require(folder.is_dir() and not folder.is_symlink())
    for name, content in files.items():
        path = folder / name
        if args.out:
            with path.open("xb") as f:
                f.write(content)
        else:
            require(path.is_file() and not path.is_symlink() and path.stat().st_size <= 1 << 20)
            require(path.read_bytes().replace(b"\r\n", b"\n") == content, "replay differs")
    print(files["summary.json"].decode(), end="")


if __name__ == "__main__":
    main()
