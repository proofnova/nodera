"""Replay one fixed damped trend ensemble on the four bundled annual histories offline."""

import argparse
import csv
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import ensemble

REPORTS = Path(__file__).resolve().parents[1] / "reports"
PROTOCOL = "7d0cdea845e0fdcfc478b440f417c124fe08f57f"
PROGRAMS = "bf8a9754b6b627e460c26b739d1a68c5ccabdf8f"


def generate():
    return ensemble.generate(REPORTS, PROTOCOL, PROGRAMS)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--check", type=Path, help="recompute and verify both published files")
    mode.add_argument("--out", type=Path, help="new report directory")
    args = parser.parse_args(argv)
    try:
        files = generate()
        if args.check:
            result = ensemble.check(args.check, files)
        else:
            args.out.mkdir(parents=True, exist_ok=False)
            for name, raw in files.items():
                with (args.out / name).open("xb") as stream:
                    stream.write(raw)
            result = json.loads(files["summary.json"])
    except (OSError, ValueError, csv.Error) as error:
        parser.error(str(error))
    print(
        json.dumps(
            dict(
                mode="verified" if args.check else "generated",
                **{k: result[k] for k in ("rows", "primary_cells", "passed_cells", "criterion_met")},
            )
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
