"""Learn symmetry masks and obstacle-avoiding traces from paired grids."""

from collections import defaultdict
from itertools import chain

_SYMMETRIES = ("top_bottom", "left_right", "half_turn", "diagonal", "antidiagonal")


def _grid(grid):
    return (
        isinstance(grid, (list, tuple))
        and 1 <= len(grid) <= 30
        and all(
            isinstance(row, (list, tuple))
            and 1 <= len(row) <= 30
            and len(row) == len(grid[0])
            and all(type(v) is int and 0 <= v <= 9 for v in row)
            for row in grid
        )
    )


def _mirror(grid, symmetry):
    if symmetry == "top_bottom":
        return grid[::-1]
    if symmetry == "left_right":
        return [row[::-1] for row in grid]
    if symmetry == "half_turn":
        return [row[::-1] for row in grid[::-1]]
    if len(grid) != len(grid[0]):
        return None
    other = list(zip(*grid, strict=True))
    return other if symmetry == "diagonal" else [row[::-1] for row in other[::-1]]


def _classes(grid, bg, symmetry):
    other = _mirror(grid, symmetry)
    if other is None:
        return None
    # None denotes the untouched background. The two foreground classes are
    # whether this cell also belongs to the transformed mask.
    return [
        [None if a == bg else b != bg for a, b in zip(row, reflected, strict=True)]
        for row, reflected in zip(grid, other, strict=True)
    ]


def _overlaps(demos, query):
    palettes = [set(chain.from_iterable(grid)) for grid in [query, *(g for g, _ in demos)]]
    if any(len(colors) != 2 for colors in palettes):
        return
    for bg in sorted(set.intersection(*palettes)):
        for symmetry in _SYMMETRIES:
            colors = {None: {bg}, True: set(), False: set()}
            for grid, wanted in demos:
                classes = _classes(grid, bg, symmetry)
                if classes is None:
                    break
                for row, target in zip(classes, wanted, strict=True):
                    for label, value in zip(row, target, strict=True):
                        colors[label].add(value)
            else:
                # Require both classes to be observed, with unambiguous, distinct colors.
                if not all(len(v) == 1 for v in colors.values()) or len(set.union(*colors.values())) != 3:
                    continue
                query_classes = _classes(query, bg, symmetry)
                if query_classes is not None:
                    palette = {k: next(iter(values)) for k, values in colors.items()}
                    yield f"overlap_{symmetry}", [[palette[k] for k in row] for row in query_classes]


def _turn(grid, n):
    for _ in range(n % 4):
        grid = [list(row) for row in zip(*grid[::-1], strict=True)]
    return grid


def _paths(grid, bg, ink, turns):
    """Turn the source edge to the left and sweep forward one column at a time."""
    field = _turn(grid, turns)
    h, w = len(field), len(field[0])
    starts = [r for r, row in enumerate(field) if row[0] == ink]
    if not starts or any(ink in row[1:] for row in field):
        return None

    # A bit per visited cell bounds storage even when many branches merge.
    def bit(r, c):
        return 1 << (r * w + c)

    visited = escaped = 0
    for origin in starts:
        # A state records the current lane and the lane to return to after a detour.
        active = {(origin, origin): bit(origin, 0)}
        for c in range(1, w):
            nxt = defaultdict(int)
            for (r, home), path in active.items():
                if field[r][c] == bg:
                    dest = home if field[home][c] == bg else r
                    nxt[dest, dest] |= path | bit(r, c) | bit(dest, c)
                else:
                    # A second obstruction can split an existing detour again.
                    for side in (r - 1, r + 1):
                        if 0 <= side < h and field[side][c - 1] == bg:
                            shoulder = bit(side, c - 1)
                            visited |= shoulder
                            if field[side][c] == bg:
                                nxt[side, r] |= path | shoulder | bit(side, c)
            if not nxt:
                active = {}
                break
            # If a branch reaches a moving lane nearer its source, the traces merge.
            # Process from outside in so chains of adjacent lanes merge in the same step.
            for r, home in sorted(nxt, key=lambda pair: -abs(pair[0] - origin)):
                visited |= nxt[r, home]
                nearer = r + (1 if r < origin else -1)
                if r != origin and (nearer, nearer) in nxt:
                    nxt[nearer, nearer] |= nxt.pop((r, home))
            active = nxt
        for path in active.values():
            escaped |= path

    def paint(mask):
        result = [
            [ink if mask & bit(r, c) else value for c, value in enumerate(row)] for r, row in enumerate(field)
        ]
        return _turn(result, -turns)

    return paint(visited), paint(escaped)


def _traces(demos, query):
    changes = {
        (a, b)
        for grid, wanted in demos
        for row, target in zip(grid, wanted, strict=True)
        for a, b in zip(row, target, strict=True)
        if a != b
    }
    if len(changes) != 1:
        return
    ((bg, ink),) = changes
    if not any(v not in (bg, ink) for g, _ in demos for row in g for v in row):
        return
    for turns, edge in enumerate(("left", "bottom", "right", "top")):
        modes = [0, 1]
        for grid, wanted in demos:
            paths = _paths(grid, bg, ink, turns)
            if paths is None:
                break
            modes = [i for i in modes if paths[i] == wanted]
            if not modes:
                break
        else:
            paths = _paths(query, bg, ink, turns)
            if paths is not None:
                for i in modes:
                    policy = ("visited", "through")[i]
                    yield f"detour_{edge}_{policy}", paths[i]


def proposals(demos, query):
    """Return distinct predictions from rules consistent with every complete demonstration."""
    if not demos or not _grid(query):
        return []
    for grid, wanted in demos:
        if not _grid(grid) or not _grid(wanted) or len(grid) != len(wanted) or len(grid[0]) != len(wanted[0]):
            return []
    answers = []
    for name, output in chain(_traces(demos, query), _overlaps(demos, query)):
        if not any(answer["output"] == output for answer in answers):
            answers.append(dict(rule=name, output=output))
            if len(answers) == 3:
                break
    return answers
