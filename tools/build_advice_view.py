"""Build a standalone Korean decision-flow explorer from pinned aggregate cells."""

import argparse
import csv
import html
import io
import json
import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import advice
from nodera.academy import loads, require
from nodera.comparison import _read
from tools.apprentice_view import _hash

ROOT = Path(__file__).resolve().parents[1] / "reports"
DIGEST = "d16e99ce2fac4c245b0bad9232dc4f56c91703008513c364b26fa8cea61d39b0"


def _counts(cells, group):
    flow = dict(retained=0, recoveries=0, losses=0, missed=0, advice=0)
    outcomes = (("missed", "recoveries"), ("losses", "retained"))
    for row in cells:
        n = int(row[group]) if group != "all" else int(row["same"]) + int(row["different"])
        flow[outcomes[int(row["initial"])][int(row["final"])]] += n
        flow["advice"] += int(row["advice"]) * n
    return flow


def views(root):
    folder = Path(root) / "advice"
    require(not folder.is_symlink())
    info = loads(_read(folder / "summary.json", DIGEST))
    raw = _read(folder / "trials.csv", info["trials_sha256"])
    stats = advice.recount(raw, {k: v["changes"] for k, v in info["conditions"].items()})
    require(all(info[k] == v for k, v in stats.items()))
    rows = list(csv.DictReader(io.StringIO(raw), strict=True))
    result = {}
    for name in advice.CONDITIONS:
        cells = [r for r in rows if r["condition"] == name]
        result[name] = {g: _counts(cells, g) for g in ("all", "same", "different")}
    return result


def render(root):
    data = html.escape(json.dumps(views(root), separators=(",", ":")), quote=False)
    page = Path(__file__).with_name("advice_view.html").read_text(encoding="utf-8")
    for tag in ("script", "style"):
        content = page.split(f"<{tag}>")[1].split(f"</{tag}>")[0]
        page = page.replace(f"@{tag}@", _hash(content))
    return page.replace("@data@", data).encode()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="new standalone HTML file")
    mode.add_argument("--check", type=Path, help="compare an existing HTML file to the rebuilt page")
    args = parser.parse_args(argv)
    try:
        raw = render(ROOT)
        if args.out:
            with args.out.open("xb") as stream:
                stream.write(raw)
        else:
            with args.check.open("rb") as stream:
                require(stream.read(65536).replace(b"\r\n", b"\n") == raw, "page changed")
    except (OSError, ValueError) as error:
        parser.error(str(error))
    print("verified" if args.check else "generated", len(raw))
    return 0


if __name__ == "__main__":
    sys.exit(main())
