"""A frozen pixel-rule baseline. Input contains no file names or answer metadata."""

from .academy import require


def _bits(rgb, width, top, left):
    # Each little-endian byte represents a pixel. Zeros identify the white background.
    return int.from_bytes(
        bytes(
            int(rgb[k] + rgb[k + 1] + rgb[k + 2] < 576)
            for y in range(top, top + 100)
            for k in range((y * width + left) * 3, (y * width + left + 100) * 3, 3)
        ),
        "little",
    )


def _outputs(a, b):
    return a, b, a ^ b, a | b, a & b, a & ~b, b & ~a


def choose(prompt, options):
    """Learn the most consistent forward operation along either axis, keeping ties."""
    require(type(prompt) is bytes and len(prompt) == 270000)
    require(len(options) == 8 and all(type(t) is bytes and len(t) == 30000 for t in options))
    cells = [_bits(prompt, 300, 100 * (i // 3), 100 * (i % 3)) for i in range(8)]
    choices = [_bits(image, 100, 0, 0) for image in options]
    fits = []
    for order in (range(8), (0, 3, 6, 1, 4, 7, 2, 5)):
        a, b, c, d, e, f, g, h = (cells[k] for k in order)
        for ab, de, gh in zip(_outputs(a, b), _outputs(d, e), _outputs(g, h), strict=True):
            err = (ab ^ c).bit_count() + (de ^ f).bit_count()
            fits.append((err, gh))
    minimum = min(error for error, _ in fits)
    predictions = [pred for error, pred in fits if error == minimum]
    penalties = [sum((tile ^ p).bit_count() for p in predictions) for tile in choices]
    return "ABCDEFGH"[penalties.index(min(penalties))]
