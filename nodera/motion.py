"""Infer shared moves, alignments and copies from examples with preserved dimensions."""

from collections import Counter
from itertools import product

from .induction import _grid, _shape
from .structural import _attributes, _flat, _parts, _selections

# For each axis, preserve position, anchor to the canvas, or line up with the
# other objects. Use doubled center coordinates to keep rounding deterministic.
_ANCHORS = ("stay", "middle", "start", "end", "align", "before", "after", "low", "high")
_STEPS = tuple(pair for pair in product((-1, 0, 1), repeat=2) if any(pair))


def _offsets(size, pos, refs):
    lo, hi = min(pos), max(pos)
    offsets = dict(stay=0, middle=(size - 1 - lo - hi) // 2, start=-lo, end=size - 1 - hi)
    if refs:
        a, b = min(refs), max(refs)
        offsets.update(
            align=(a + b - lo - hi) // 2, before=a - hi - 1, after=b - lo + 1, low=a - lo, high=b - hi
        )
    return offsets


def _choices(grid, bg, kind):
    parts = _parts(grid, bg, kind)
    if not parts or len(parts) > 64:
        return {}
    all_cells = tuple(sorted(p for part in parts for p in part))
    choices = {"all": all_cells}
    for label, idx in _selections(_attributes(grid, parts)):
        choices[label] = tuple(parts[idx])
    return choices


def _placements(grid, bg, part):
    h, w = _shape(grid)
    moving = set(part)
    static = {
        (i, j) for i, row in enumerate(grid) for j, v in enumerate(row) if v != bg and (i, j) not in moving
    }
    rows, cols = zip(*part, strict=True)
    ys = _offsets(h, rows, [y for y, _ in static])
    xs = _offsets(w, cols, [x for _, x in static])
    offsets = {}
    for dy, dx in _STEPS:
        distance = 0
        for n in range(1, max(h, w)):
            if any(
                not (0 <= y + n * dy < h and 0 <= x + n * dx < w) or (y + n * dy, x + n * dx) in static
                for y, x in part
            ):
                break
            distance = n
        offsets[f"slide/{dy}/{dx}"] = distance * dy, distance * dx
        for step in (1, 2, 3):
            if step <= distance:
                offsets[f"step/{step}/{dy}/{dx}"] = step * dy, step * dx
    for r, c in product(_ANCHORS, repeat=2):
        if r in ys and c in xs:
            offsets[f"{r}/{c}"] = ys[r], xs[c]
    return offsets


def _render(grid, bg, part, delta, copy):
    dy, dx = delta
    if dy == dx == 0:
        return grid
    h, w = _shape(grid)
    out = list(map(list, grid))
    if not copy:
        for y, x in part:
            out[y][x] = bg
    for y, x in part:
        ny, nx = y + dy, x + dx
        if not (0 <= ny < h and 0 <= nx < w) or out[ny][nx] not in (bg, grid[y][x]):
            return None
        out[ny][nx] = grid[y][x]
    return tuple(map(tuple, out))


def proposals(demos, query):
    examples = [(_grid(g), _grid(t)) for g, t in demos]
    if not examples or any(_shape(g) != _shape(t) for g, t in examples):
        return []
    grids = [g for g, _ in examples] + [_grid(query)]
    targets = [t for _, t in examples]
    backgrounds = tuple(Counter(_flat(g)).most_common(1)[0][0] for g in grids)
    seen, answers = set(), {}
    for kind in ("pigment", "mixed4", "same4", "mixed8"):
        choices = [_choices(g, bg, kind) for g, bg in zip(grids, backgrounds, strict=True)]
        for label in choices[0]:
            if not all(label in group for group in choices):
                continue
            parts = tuple(group[label] for group in choices)
            if parts in seen:
                continue
            seen.add(parts)
            sets = [_placements(*args) for args in zip(grids, backgrounds, parts, strict=True)]
            shifts = set()
            for action in sets[0]:
                if not all(action in moves for moves in sets):
                    continue
                offsets = tuple(moves[action] for moves in sets)
                if offsets in shifts:
                    continue
                shifts.add(offsets)
                for copy in (False, True):
                    if not all(
                        _render(grids[i], backgrounds[i], parts[i], offsets[i], copy) == target
                        for i, target in enumerate(targets)
                    ):
                        continue
                    out = _render(grids[-1], backgrounds[-1], parts[-1], offsets[-1], copy)
                    if out is not None:
                        mode = "copy" if copy else "move"
                        answers.setdefault(
                            out, dict(rule=f"{mode}/{kind}/{label}/{action}", output=list(map(list, out)))
                        )
                        if len(answers) == 3:
                            return list(answers.values())
    return list(answers.values())
