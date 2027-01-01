"""Small geometric expansion families, admitted only on exact demonstration agreement."""

from collections import Counter
from itertools import chain, permutations


def _shape(g):
    return len(g), len(g[0])


def _paper(h, w, color):
    if 1 <= h <= 30 and 1 <= w <= 30:
        return [[color] * w for _ in range(h)]


def _slant(g, pad):
    h, w = _shape(g)
    if h + w - 1 <= 30:
        return [[pad] * (h - 1 - i) + list(row) + [pad] * i for i, row in enumerate(g)]


def _offset(g, pad):
    h, w = _shape(g)
    if h % 2 == 0 and max(h, w) < 30:
        return (
            [list(row) + [pad] for row in g[: h // 2]]
            + [[pad] * (w + 1)]
            + [[pad] + list(row) for row in g[h // 2 :]]
        )


def _product(g, pad):
    h, w = _shape(g)
    if max(h, w) ** 2 <= 30:
        return [[v if v == p else pad for p in outer for v in inner] for outer in g for inner in g]


def _frames(g):
    h, w = _shape(g)
    if h % 2 or w % 2 or h * w > 60:
        return
    patches = [
        (g[r][c], g[r][c + 1], g[r + 1][c], g[r + 1][c + 1]) for r in range(0, h, 2) for c in range(0, w, 2)
    ]
    mid = len(patches)

    def cell(r, c):
        ring = max(abs(2 * r + 1 - 2 * mid), abs(2 * c + 1 - 2 * mid)) // 2
        return patches[ring][2 * (r >= mid) + (c >= mid)]

    return [[cell(r, c) for c in range(2 * mid)] for r in range(2 * mid)]


def _turns(g, repeats):
    h, w = _shape(g)
    if h != w or not 0 < 2 * h * repeats <= 30:
        return
    tiles = [g]
    for _ in range(3):
        tiles.append(list(zip(*tiles[-1][::-1], strict=True)))
    out = []
    for left, right in ((2, 1), (3, 0)):
        tile = [
            (list(a) * repeats + list(b) * repeats) for a, b in zip(tiles[left], tiles[right], strict=True)
        ]
        out.extend(row[:] for _ in range(repeats) for row in tile)
    return out


def _motif(g):
    colors = Counter(chain.from_iterable(g))
    if len(colors) != 2:
        return
    (bg, n), (ink, m) = colors.most_common()
    if n == m:
        return
    spots = [(r, c) for r, row in enumerate(g) for c, v in enumerate(row) if v == ink]
    ys, xs = zip(*spots)
    y, x = min(ys), min(xs)
    crop = [row[x : max(xs) + 1] for row in g[y : max(ys) + 1]]
    return bg, ink, y, x, crop


def _triangle(g, shape, scale):
    item = _motif(g)
    if not item:
        return
    bg, ink, y, x, crop = item
    h, w = _shape(crop)
    height, width = shape
    size = h * scale
    if h != w or h < 2 or size > min(shape):
        return
    for dy in (1, -1):
        for dx in (1, -1):
            if y != (0 if dy > 0 else len(g) - h) or x != (0 if dx > 0 else len(g[0]) - w):
                continue
            aligned = [row[::dx] for row in crop[::dy]]
            if any(
                (v == ink) != (r == 0 or c == 0) for r, row in enumerate(aligned) for c, v in enumerate(row)
            ):
                continue
            out = _paper(height, width, bg)
            for i in range(size):
                out[0][i] = out[i][0] = out[i][size - i - 1] = ink
            return [row[::dx] for row in out[::dy]]


def _wallpaper(g, shape, scale, outer, inner):
    item = _motif(g)
    if not item:
        return
    bg, ink, _, _, crop = item
    h, w = _shape(crop)
    oh, ow = shape
    top, left = (oh - scale * h) // 2, (ow - scale * w) // 2
    if min(top, left) < 0 or (oh - scale * h) % 2 or (ow - scale * w) % 2:
        return

    def cell(r, c):
        r, c = r - top, c - left
        if 0 <= r < scale * h and 0 <= c < scale * w:
            return inner if crop[r % h][c % w] == ink else bg
        return outer if crop[r % h][c % w] == ink else bg

    return [[cell(i, j) for j in range(ow)] for i in range(oh)]


def _lattice(g, shape, gap):
    h, w = _shape(g)
    bg = g[0][0]
    if (
        min(h, w) < 3
        or not h % 2
        or not w % 2
        or any(v != bg and (i % 2 == 0 or j % 2 == 0) for i, row in enumerate(g) for j, v in enumerate(row))
    ):
        return
    oh, ow = shape
    sy, ry = divmod(oh - gap, h // 2)
    sx, rx = divmod(ow - gap, w // 2)
    if rx or ry or min(sy, sx) <= gap:
        return
    out = _paper(oh, ow, bg)
    for r in range(1, h, 2):
        for c in range(1, w, 2):
            ink = g[r][c]
            if ink == bg:
                continue
            y, x = (r // 2) * sy + gap, (c // 2) * sx + gap
            # Merge horizontal runs first. Only isolated tiles can join a vertical run.
            right = c + 2 < w and g[r][c + 2] == ink
            down = (
                r + 2 < h
                and g[r + 2][c] == ink
                and not any(g[i][j] == ink for i in (r, r + 2) for j in (c - 2, c + 2) if 0 <= j < w)
            )
            for i in range(y, y + sy - (0 if down else gap)):
                for j in range(x, x + sx - (0 if right else gap)):
                    out[i][j] = ink
    return out


def _quadrants(g, bg):
    h, w = _shape(g)
    if h % 2 or w % 2:
        return
    h, w = h // 2, w // 2
    oh = sum(v != bg for row in g[:h] for v in row[:w])
    ow = sum(v != bg for row in g[:h] for v in row[w:])
    if not min(oh, ow) or max(oh, ow) > 30:
        return

    def cell(i, j):
        tile = g[h + i % h][w + j % w]
        return tile if tile != bg else g[h + i * h // oh][j * w // ow]

    return [[cell(i, j) for j in range(ow)] for i in range(oh)]


def _families(g, expected):
    h, w = _shape(g)
    oh, ow = shape = _shape(expected)
    if h % 2 == w % 2 == 0 and oh == ow == h * w // 2:
        yield _frames, ()
    if h == w and oh == ow and oh % (2 * h) == 0:
        yield _turns, (oh // (2 * h),)
    if (oh, ow) == (h, w + h - 1) and h > 1:
        yield _slant, (expected[0][0],)
    if (oh, ow) == (h + 1, w + 1):
        yield _offset, (expected[h // 2][0],)
    if (oh, ow) == (h * h, w * w) and h * w > 1:
        for color in sorted(set(chain.from_iterable(expected))):
            yield _product, (color,)
    if h % 2 == w % 2 == 0:
        for bg in sorted(set(chain.from_iterable(g))):
            yield _quadrants, (bg,)
    if h % 2 and w % 2:
        for gap in range(1, min(shape) // 2 + 1):
            yield _lattice, (shape, gap)
    item = _motif(g)
    if item and oh > h and ow > w:
        bg, _, _, _, crop = item
        colors = set(chain.from_iterable(expected)) - {bg}
        mh, mw = _shape(crop)
        for scale in range(1, min(oh // mh, ow // mw) + 1):
            if len(colors) == 1:
                yield _triangle, (shape, scale)
            if len(colors) == 2:
                for outer, inner in permutations(sorted(colors)):
                    yield _wallpaper, (shape, scale, outer, inner)


def _valid(g):
    return (
        isinstance(g, (list, tuple))
        and 1 <= len(g) <= 30
        and all(
            isinstance(row, (list, tuple))
            and 1 <= len(row) <= 30
            and len(row) == len(g[0])
            and all(type(v) is int and 0 <= v <= 9 for v in row)
            for row in g
        )
    )


def proposals(demos, query):
    """Fit structural choices, palette, scale and canvas size exclusively from the demonstrations."""
    if not demos or not _valid(query) or not all(_valid(x) and _valid(y) for x, y in demos):
        return []
    answers = []
    for family, args in _families(*demos[0]):
        if any(family(source, *args) != target for source, target in demos):
            continue
        output = family(query, *args)
        if output is not None and not any(r["output"] == output for r in answers):
            answers.append(dict(rule="expand_" + family.__name__.lstrip("_"), output=output))
            if len(answers) == 3:
                break
    return answers
