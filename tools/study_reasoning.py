"""Prepare isolated IQ1 visual input and replay the score from the original archive."""

import argparse
import csv
import hashlib
import hmac
import io
import json
import sys
from pathlib import Path
from zipfile import ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import matrix_rule, reasoning
from nodera.academy import read, require, save

SOURCE = "99e3a918c0f3452ea25c38788bfa713b34a49f4370529dc0591cc4fc12ec2743"
LABELS = "ABCDEFGH"


def permutation(secret, i):
    require(len(secret) == 32 and 1 <= i <= 25)
    return sorted(range(1, 9), key=lambda j: hmac.digest(secret, f"{i}:{j}".encode("ascii"), "sha256"))


def _rgb(z, i, name):
    from PIL import Image

    with Image.open(io.BytesIO(z.read(f"IQ1/questions/{i}/{name}.png"))) as src:
        require(src.mode == "RGBA" and src.size == ((300, 300) if name == "q" else (100, 100)))
        white = Image.new("RGBA", src.size, "white")
        return Image.alpha_composite(white, src).convert("RGB").tobytes()


def sheets(path, secret):
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SOURCE, "wrong IQ1 version")
    items = []
    digest = hashlib.sha256()
    with ZipFile(io.BytesIO(raw)) as z:
        for i in range(1, 26):
            prompt = _rgb(z, i, "q")
            choices = tuple(_rgb(z, i, "a" if j == 8 else str(j)) for j in permutation(secret, i))
            digest.update(prompt)
            for tile in choices:
                digest.update(tile)
            items.append((prompt, choices))
    return items, digest.hexdigest()


def category(code):
    if code == "10":
        return "human_correct"
    if code in tuple("1234567"):
        return "wrong"
    return "missing" if code.upper() in ("", "0", "NA") else "unrecognized"


def responses(text, items):
    reader = csv.reader(io.StringIO(text, newline=""), strict=True)
    require(next(reader) == [*(f"Q{i}" for i in range(1, 26)), "score", "gender", "age"])
    histograms = {label: [0] * (b - a + 1) for label, (a, b) in reasoning.BLOCKS.items()}
    discrepancies = 0
    for row in reader:
        require(len(row) == 28)
        hits = []
        for code, item in zip(row[:25], items, strict=True):
            kind = category(code.strip())
            item[kind] += 1
            hits.append(kind == "human_correct")
        discrepancies += str(sum(hits)) != row[25]
        for label, (a, b) in reasoning.BLOCKS.items():
            histograms[label][sum(hits[a:b])] += 1
    return histograms, discrepancies


def generate(path, root, secret):
    predictions = reasoning.predictions(root)
    inputs, digest = sheets(path, secret)
    require(digest == reasoning.WORKSHEET_HASH, "prepared items do not match the original presentation")
    guesses = [matrix_rule.choose(prompt, options) for prompt, options in inputs]
    require(guesses == [r["program"] for r in predictions], "pixel predictions differ")
    items = []
    for i, (_, options) in enumerate(inputs, 1):
        key = LABELS[permutation(secret, i).index(8)]
        items.append(
            dict(
                item=i,
                key=key,
                repeated_options=8 - len(set(options)),
                **dict.fromkeys(reasoning.RESPONSES, 0),
            )
        )
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == SOURCE)
    with ZipFile(io.BytesIO(raw)) as z:
        histograms, discrepancies = responses(z.read("IQ1/data.csv").decode("utf-8-sig"), items)
    return reasoning.summarize(predictions, secret, items, histograms, discrepancies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True, help="pinned IQ1.zip")
    parser.add_argument(
        "--reports", type=Path, default=Path("reports"), help="reports root with the committed predictions"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--check", action="store_true", help="recreate the published summary from raw images and answers"
    )
    mode.add_argument(
        "--seed", type=Path, help="create a new summary from a file holding the committed 32 raw bytes"
    )
    args = parser.parse_args()
    path = args.reports / "reasoning" / "summary.json"
    if args.check:
        original = read(path)
        seed = bytes.fromhex(original["shuffle_seed_hex"])
    else:
        seed = args.seed.read_bytes()
    report = generate(args.archive, args.reports, seed)
    if args.check:
        require(report == original, "archive replay changed the study")
        reasoning.verify(args.reports)
    else:
        save(path, report)
    print(json.dumps(report["groups"], indent=2))


if __name__ == "__main__":
    main()
