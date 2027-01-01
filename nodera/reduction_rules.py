"""Read border instructions or recombine panels, retaining only exact demonstration fits."""

from collections import Counter

from .tile_rules import _grid


def _transpose(grid):
    return [list(col) for col in zip(*grid, strict=True)]


def _marker(strip):
    counts = Counter(strip)
    if len(strip) >= 3 and len(counts) == 2 and min(counts.values()) == 1:
        return next(i for i, color in enumerate(strip) if counts[color] == 1)
    return None


def _shift(grid, top, left):
    """A single contrasting cell on each selected header specifies a cyclic displacement."""
    body = [row[left:] for row in grid[top:]]
    if not body or not body[0]:
        return None
    dy = _marker([row[0] for row in grid[top:]]) if left else 0
    dx = _marker(grid[0][left:]) if top else 0
    if dy is None or dx is None:
        return None
    return [row[-dx:] + row[:-dx] for row in body[-dy:] + body[:-dy]]


def _runs(mask):
    start = None
    for i, occupied in enumerate([*mask, False]):
        if occupied and start is None:
            start = i
        elif not occupied and start is not None:
            yield start, i
            start = None


def _inventory(grid):
    """Numbered axes indicate the fast and slow scan directions from their common corner."""
    if min(len(grid), len(grid[0])) < 4:
        return None
    for reverse_rows in (False, True):
        for reverse_cols in (False, True):
            rows = grid[::-1] if reverse_rows else grid
            frame = [row[::-1] if reverse_cols else row for row in rows]
            top = set(frame[0][1:])
            side = {r[0] for r in frame[1:]}
            if len(top) != 1 or len(side) != 1 or top == side or frame[0][0] in top | side:
                continue
            body = [row[1:] for row in frame[1:]]
            bg = body[0][0]
            across = frame[0][1] < frame[1][0]
            scan = body if across else _transpose(body)
            objects = []
            for start, end in _runs(any(v != bg for v in line) for line in scan):
                band = scan[start:end]
                for a, b in _runs(any(v != bg for v in col) for col in zip(*band, strict=True)):
                    part = [row[a:b] for row in band]
                    if not across:
                        part = _transpose(part)
                    if reverse_rows:
                        part.reverse()
                    if reverse_cols:
                        part = [r[::-1] for r in part]
                    if len(part) > len(part[0]):
                        part = _transpose(part)[::-1]
                    objects.append(part)
            if len(objects) < 2 or sum(len(part) for part in objects) > 30:
                return None
            width = max(len(part[0]) for part in objects)
            result = []
            for part in objects:
                extra = width - len(part[0])
                result.extend([bg] * (extra // 2) + row + [bg] * (extra - extra // 2) for row in part)
            return result
    return None


def _panels(grid):
    """Split only along complete, single-colour separators. Keep original orientation."""
    for vertical in (False, True):
        lines = grid if vertical else _transpose(grid)
        dividers = Counter(line[0] for line in lines if len(set(line)) == 1)
        for divider, count in dividers.items():
            sections = list(_runs(any(v != divider for v in line) for line in lines))
            if len(sections) != count + 1:
                continue
            pieces = [lines[start:end] for start, end in sections]
            yield vertical, pieces if vertical else [_transpose(piece) for piece in pieces]


def _slices(pieces, vertical):
    """Assign each output line to the closest panel centre along the split axis."""
    strips = pieces if vertical else [_transpose(piece) for piece in pieces]
    length = len(strips[0])
    if length < len(strips):
        return None
    result = [strips[(2 * i + 1) * len(strips) // (2 * length)][i][:] for i in range(length)]
    return result if vertical else _transpose(result)


def _stack(pieces, bg):
    """Drop each panel's nonempty rows onto the pile, preserving horizontal coordinates."""
    h, w = len(pieces[0]), len(pieces[0][0])
    pile = []
    for piece in pieces:
        used = [y for y, row in enumerate(piece) if any(v != bg for v in row)]
        if not used:
            return None
        pile = [row[:] for row in piece[used[0] : used[-1] + 1]] + pile
    if len(pile) > h:
        return None
    return [[bg] * w for _ in range(h - len(pile))] + pile


def _components(piece, bg):
    cells = {(r, c) for r, row in enumerate(piece) for c, v in enumerate(row) if v != bg}
    while cells:
        start = cells.pop()
        group = [start]
        for r, c in group:
            for point in ((r - 1, c), (r + 1, c), (r, c - 1), (r, c + 1)):
                if point in cells:
                    cells.remove(point)
                    group.append(point)
        yield group


def _assemble(pieces, bg):
    """Keep each unique largest component, sliding it just enough to avoid earlier ones."""
    h, w = len(pieces[0]), len(pieces[0][0])
    result = [[bg] * w for _ in range(h)]
    for piece in pieces:
        groups = sorted(_components(piece, bg), key=len, reverse=True)
        if not groups or (len(groups) > 1 and len(groups[0]) == len(groups[1])):
            return None
        cells = groups[0]
        ys, xs = zip(*cells, strict=True)
        moves = [
            (abs(dy) + abs(dx), dy, dx)
            for dy in range(-min(ys), h - max(ys))
            for dx in range(-min(xs), w - max(xs))
        ]
        for _, dy, dx in sorted(moves):
            if all(result[r + dy][c + dx] == bg for r, c in cells):
                for r, c in cells:
                    result[r + dy][c + dx] = piece[r][c]
                break
        else:
            return None
    return result


def _copies(pieces, vertical):
    """Stencil, component counter and two swatches encode a strip of repeated motifs."""
    if len(pieces) != 4:
        return None
    shape, counter, ink, paper = pieces
    bg = shape[0][0]
    if any(any(v != piece[0][0] for row in piece for v in row) for piece in (ink, paper)):
        return None
    if ink[0][0] == paper[0][0] or counter[0][0] != bg:
        return None
    points = [(r, c) for r, row in enumerate(shape) for c, v in enumerate(row) if v != bg]
    count = sum(1 for _ in _components(counter, bg))
    if not points or not count:
        return None
    ys, xs = zip(*points, strict=True)
    tile = [
        [ink[0][0] if v != bg else paper[0][0] for v in row[min(xs) : max(xs) + 1]]
        for row in shape[min(ys) : max(ys) + 1]
    ]
    if not vertical:
        tile = _transpose(tile)
    if (len(tile) + 1) * count - 1 > 30:
        return None
    result = []
    for i in range(count):
        if i:
            result.append([paper[0][0]] * len(tile[0]))
        result.extend(row[:] for row in tile)
    return result if vertical else _transpose(result)


def _hypotheses(grid):
    for top, left, name in [(0, 1, "rows"), (1, 0, "columns"), (1, 1, "both")]:
        yield "header_shift_" + name, _shift(grid, top, left)
    yield "axis_inventory", _inventory(grid)
    for vertical, pieces in _panels(grid):
        yield "stencil_count", _copies(pieces, vertical)
        if any(len(p) != len(pieces[0]) or len(p[0]) != len(pieces[0][0]) for p in pieces):
            continue
        yield "panel_slices", _slices(pieces, vertical)
        common = Counter(v for piece in pieces for row in piece for v in row).most_common(2)
        if len(common) < 2 or common[0][1] == common[1][1]:
            continue
        bg = common[0][0]
        yield "panel_stack", _stack(pieces, bg)
        yield "panel_assembly", _assemble(pieces, bg)


def proposals(demos, query):
    """Only submit a rule if it is unambiguous on each input and fits every output."""
    if not demos or not _grid(query):
        return []

    def derive(source):
        predictions = {}
        for name, output in _hypotheses([list(r) for r in source]):
            if output is not None:
                predictions[name] = output if predictions.get(name, output) == output else None
        return predictions

    viable = None
    for pair in demos:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(map(_grid, pair)):
            return []
        source, target = pair
        target = [list(row) for row in target]
        matches = {name for name, result in derive(source).items() if result == target}
        viable = matches if viable is None else viable & matches
        if not viable:
            return []
    results = []
    for name, output in derive(query).items():
        if name in viable and _grid(output) and all(p["output"] != output for p in results):
            results.append(dict(rule=name, output=output))
            if len(results) == 3:
                break
    return results
