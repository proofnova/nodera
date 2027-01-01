"""Infer small tile transformations from demonstrations. No fitted state persists across puzzles."""

from itertools import product


def _grid(value):
    return (
        isinstance(value, (list, tuple))
        and 1 <= len(value) <= 30
        and isinstance(value[0], (list, tuple))
        and 1 <= len(value[0]) <= 30
        and all(
            isinstance(row, (list, tuple))
            and len(row) == len(value[0])
            and all(type(c) is int and 0 <= c <= 9 for c in row)
            for row in value
        )
    )


def _shadow(grid, background, ink, offset, copies):
    """Shift the occupied mask by one step on a torus. Original colours take precedence."""
    height, width = len(grid), len(grid[0])
    dy, dx = offset
    down, across = copies
    if height * down > 30 or width * across > 30:
        return None
    tile = [list(row) for row in grid]
    for y, row in enumerate(grid):
        for x, colour in enumerate(row):
            if colour != background:
                yy, xx = (y + dy) % height, (x + dx) % width
                if grid[yy][xx] == background:
                    tile[yy][xx] = ink
    return [row * across for _ in range(down) for row in tile]


def _shadows(demos, query):
    source, target = demos[0]
    copies = len(target) // len(source), len(target[0]) // len(source[0])
    down, across = copies
    if down < 1 or across < 1 or copies == (1, 1):
        return
    # Every visible edit to the first tile must use the same background and marker.
    change = None
    for source, target in demos:
        if len(target) != down * len(source) or len(target[0]) != across * len(source[0]):
            return
        for y, row in enumerate(source):
            for x, colour in enumerate(row):
                if colour != target[y][x]:
                    pair = colour, target[y][x]
                    if change is not None and change != pair:
                        return
                    change = pair
    if change is None:
        return
    for offset in product((-1, 0, 1), repeat=2):
        if offset != (0, 0) and all(
            _shadow(source, *change, offset, copies) == target for source, target in demos
        ):
            yield _shadow(query, *change, offset, copies)


def _border(grid, background):
    """Expand cells into solid tiles and stamp the input outside every occupied boundary edge."""
    h, w = len(grid), len(grid[0])
    if h * (h + 2) > 30 or w * (w + 2) > 30:
        return None
    result = [[background] * (w * (w + 2)) for _ in range(h * (h + 2))]

    def stamp(ty, tx):
        for i, row in enumerate(grid):
            result[ty * h + i][tx * w : (tx + 1) * w] = row

    for y, row in enumerate(grid):
        for x, colour in enumerate(row):
            if colour == background:
                continue
            for i in range(h):
                result[(y + 1) * h + i][(x + 1) * w : (x + 2) * w] = [colour] * w
            # A corner has two outward normals, including on one-row or one-column inputs.
            if y == 0:
                stamp(0, x + 1)
            if y == h - 1:
                stamp(h + 1, x + 1)
            if x == 0:
                stamp(y + 1, 0)
            if x == w - 1:
                stamp(y + 1, w + 1)
    return result


def proposals(demos, query):
    """Return at most three distinct predictions, each backed by full-grid demonstration matches."""
    if (
        not _grid(query)
        or not demos
        or any(
            not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(map(_grid, pair))
            for pair in demos
        )
    ):
        return []
    examples = [(source, [list(row) for row in target]) for source, target in demos]
    predictions = []

    def add(rule, output):
        if output is not None and all(item["output"] != output for item in predictions):
            predictions.append(dict(rule=rule, output=output))

    # The four unused corner tiles expose the background even when it is the minority colour.
    background = examples[0][1][0][0]
    if any(v != background for source, _ in examples for row in source for v in row) and all(
        _border(source, background) == target for source, target in examples
    ):
        add("border_motifs", _border(query, background))
    for output in _shadows(examples, query):
        add("tiled_shadow", output)
        if len(predictions) == 3:
            break
    return predictions
