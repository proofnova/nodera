"""Prepare isolated IQ1 visual input and replay the score from the original archive."""

import hashlib
import hmac
import io
import sys
from pathlib import Path
from zipfile import ZipFile

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera.academy import require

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
