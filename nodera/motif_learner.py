"""Small symbolic learners for motifs, with no task-specific data.

A candidate is a procedure, including its choices of mask, alignment and
output extent. The same procedure must reproduce every demonstration.
Negative values are used only internally for unobserved cells.
"""

from collections import Counter, defaultdict
from itertools import product

Grid = list[list[int]]


def _size(a):
    return len(a), len(a[0])


def _mode(a):
    return Counter(v for row in a for v in row).most_common(1)[0][0]


def _box(cells):
    yy, xx = zip(*((y, x) for y, x, *_ in cells))
    return min(yy), min(xx), max(yy) + 1, max(xx) + 1


def _crop(a, rect):
    y, x, b, r = rect
    return [row[x:r] for row in a[y:b]]


def _transpose(a):
    return [list(col) for col in zip(*a)]


def _extent(a, spec):
    if spec[0] == "fixed":
        return spec[1:]
    h, w = _size(a)
    return h * spec[1] + spec[2], w * spec[3] + spec[4]


def _dimensions(demos):
    """Prefer proportional growth when there is evidence for it."""
    a, b = demos[0]
    h, w = _size(a)
    u, v = _size(b)
    specs = [
        ("scale", u // h, 0, v // w, 0),
        ("extend", 1, u - h, 1, v - w),
        ("fixed", u, v),
    ]
    for spec in specs:
        if all(_extent(src, spec) == _size(dst) for src, dst in demos):
            yield spec


def _mask_sets(demos, same):
    # Reconstructing an input-size image can only affect masked cells.
    if same:
        changes = [{v for row, out in zip(a, b) for v, z in zip(row, out) if v != z} for a, b in demos]
        colors = set.union(*changes)
        if 1 <= len(colors) <= 3:
            yield tuple(sorted(colors))
        if all(c <= {_mode(a)} for c, (a, _) in zip(changes, demos)):
            yield "mode"
        if all(len(c) <= 1 for c in changes):
            yield "rectangle"
    else:
        yield ()
        common = set.intersection(*[{v for row in a for v in row} for a, _ in demos])
        for v in sorted(common):
            yield (v,)
        yield "rectangle"
        yield "mode"


def _masked(a, mask):
    h, w = _size(a)
    if mask == "mode":
        mask = (_mode(a),)
    elif mask == "rectangle":
        # A rectangular cover can have a different color in each example.
        groups = defaultdict(list)
        for y, row in enumerate(a):
            for x, v in enumerate(row):
                groups[v].append((y, x))
        options = []
        for v, coords in groups.items():
            y, x, b, r = _box(coords)
            if len(coords) == (b - y) * (r - x) and len(coords) < h * w:
                options.append((len(coords), v))
        if not options:
            return None
        mask = (max(options)[1],)
    missing = [(y, x) for y, row in enumerate(a) for x, v in enumerate(row) if v in mask]
    if len(missing) == h * w or (mask and not missing):
        return None
    partial = [row[:] for row in a]
    for y, x in missing:
        partial[y][x] = -1
    return partial, _box(missing) if missing else None


def _index(i, n, kind):
    if kind == "repeat" or n == 1:
        return i % n
    if kind == "flip":
        return n - 1 - i % n if (i // n) % 2 else i % n
    j = i % (2 * n - 2)
    return min(j, 2 * n - 2 - j)


def _periods(a, kind):
    """Find consistent row equivalences, combining disjoint observations."""
    h, w = _size(a)
    for p in range(1, h + 1):
        rows = [[-1] * w for _ in range(p)]
        for i, row in enumerate(a):
            merged = rows[_index(i, p, kind)]
            for j, val in enumerate(row):
                if val >= 0:
                    if merged[j] not in (-1, val):
                        break
                    merged[j] = val
            else:
                continue
            break
        else:
            yield p, rows


def _tile(a, h, w, vert, horiz):
    # A row period alone need not be compatible with a column period
    # across a hole. Merge both axes before accepting a tile.
    best = None
    lower, _ = next(_periods(_transpose(a), horiz))
    for p, rows in _periods(a, vert):
        if best and p * lower >= best[0]:
            break
        q, cols = next(_periods(_transpose(rows), horiz))
        if best is None or p * q < best[0]:
            best = (p * q, p, q, cols)
    _, p, q, cols = best
    xs = [_index(x, q, horiz) for x in range(w)]
    return [[cols[x][_index(y, p, vert)] for x in xs] for y in range(h)]


def _project(a, h, w, dy, dx):
    """Learn a periodic sequence on an oblique axis, e.g. diagonal bands."""
    obs = [(dy * y + dx * x, v) for y, row in enumerate(a) for x, v in enumerate(row) if v >= 0]
    for p in range(1, max(_size(a)) + 1):
        seq = [-1] * p
        for i, v in obs:
            if seq[i % p] not in (-1, v):
                break
            seq[i % p] = v
        else:
            return [[seq[(dy * y + dx * x) % p] for x in range(w)] for y in range(h)]
    return None


def _lines(a, w):
    result = []
    for row in a:
        for p in range(1, len(row) + 1):
            seq = [-1] * p
            for i, v in enumerate(row):
                if v >= 0:
                    if seq[i % p] not in (-1, v):
                        break
                    seq[i % p] = v
            else:
                result.append([seq[j % p] for j in range(w)])
                break
    return result


def _turn(y, x, t):
    if t & 4:
        y, x = x, y
    return (-y if t & 2 else y), (-x if t & 1 else x)


_GROUPS = (
    ("horizontal", (1,)),
    ("vertical", (2,)),
    ("half-turn", (3,)),
    ("axes", (1, 2, 3)),
    ("diagonal", (4,)),
    ("antidiagonal", (7,)),
    ("rotations", (3, 5, 6)),
    ("square", (1, 2, 3, 4, 5, 6, 7)),
)


def _symmetry(a, group, rect):
    """Complete orbits from visible members. Leave ambiguous cells hidden."""
    y0, x0, y1, x1 = rect
    if group[-1] >= 4 and y1 - y0 != x1 - x0:
        return None
    out = [row[:] for row in a]
    for y in range(y0, y1):
        for x in range(x0, x1):
            if a[y][x] >= 0:
                continue
            seen = -1
            for t in group:
                iy, ix = (x - x0, y - y0) if t & 4 else (y - y0, x - x0)
                v = a[y1 - 1 - iy if t & 2 else y0 + iy][x1 - 1 - ix if t & 1 else x0 + ix]
                if v >= 0:
                    if seen not in (-1, v):
                        seen = -1
                        break
                    seen = v
            out[y][x] = seen
    return out


def _reconstructions(partial, h, w, keys):
    ih, iw = _size(partial)
    if (ih, iw) == (h, w):
        known = [(i, j) for i, row in enumerate(partial) for j, v in enumerate(row) if v >= 0]
        rect = _box(known)
        for prefix, region in (("canvas", (0, 0, h, w)), ("object", rect)):
            for name, group in _GROUPS:
                key = f"{prefix}-{name}"
                if keys is None or key in keys:
                    yield key, _symmetry(partial, group, region)
    for vert, horiz in (
        ("repeat", "repeat"),
        ("flip", "flip"),
        ("repeat", "flip"),
        ("flip", "repeat"),
        ("bounce", "bounce"),
        ("repeat", "bounce"),
        ("bounce", "repeat"),
    ):
        key = f"tile-{vert}-{horiz}"
        if keys is None or key in keys:
            yield key, _tile(partial, h, w, vert, horiz)
    for dy, dx in ((1, 1), (1, -1), (1, 2), (1, -2), (2, 1), (2, -1), (1, 3), (1, -3), (3, 1), (3, -1)):
        key = f"bands-{dy}-{dx}"
        if keys is None or key in keys:
            yield key, _project(partial, h, w, dy, dx)
    if h == ih and (keys is None or "rows" in keys):
        yield "rows", _lines(partial, w)
    if w == iw and (keys is None or "columns" in keys):
        yield "columns", _transpose(_lines(_transpose(partial), h))


def _repaired(a, masked, spec, keys):
    partial, box = masked
    h, w = _size(a) if spec == "patch" else _extent(a, spec)
    if not (1 <= h <= 30 and 1 <= w <= 30):
        return
    if spec == "patch" and box is None:
        return
    for name, grid in _reconstructions(partial, h, w, keys):
        if grid is None:
            continue
        if (h, w) == _size(a):
            # For a background mask, some entire orbits may be empty.
            for y, row in enumerate(grid):
                for x, v in enumerate(row):
                    if v < 0:
                        row[x] = a[y][x]
        if spec == "patch":
            grid = _crop(grid, box)
        if all(-1 not in row for row in grid):
            yield name, grid


def _patterns(demos, query, same):
    sizes = list(_dimensions(demos))
    if same:
        sizes = sizes[:1]
    else:
        sizes.insert(0, "patch")
    overlap_changes = any(v != z for a, b in demos for row, out in zip(a, b) for v, z in zip(row, out))
    seen = set()
    masks = set()
    for mask in _mask_sets(demos, same):
        masked = [_masked(a, mask) for a, _ in demos]
        target = _masked(query, mask)
        if not all(masked) or target is None:
            continue
        hidden = tuple(tuple(tuple(row) for row in partial) for partial, _ in [*masked, target])
        if hidden in masks:
            continue
        masks.add(hidden)
        for spec in sizes:
            if spec == "patch":
                if any(
                    box is None or _size(_crop(a, box)) != _size(b) for (_, box), (a, b) in zip(masked, demos)
                ):
                    continue
            else:
                if mask and not overlap_changes:
                    continue
                if any(
                    any(v >= 0 and v != z for row, out in zip(p, b) for v, z in zip(row, out))
                    for (p, _), (_, b) in zip(masked, demos)
                ):
                    continue
            signature = (str(mask), spec == "patch", _extent(query, spec) if spec != "patch" else None)
            if signature in seen:
                continue
            seen.add(signature)
            keys = None
            for (a, b), m in zip(demos, masked):
                keys = {key for key, grid in _repaired(a, m, spec, keys) if grid == b}
                if not keys:
                    break
            if keys:
                for name, grid in _repaired(query, target, spec, keys):
                    yield f"{name}/{mask}/{spec}", grid


def _components(a, bg, diagonal):
    h, w = _size(a)
    seen = set()
    shapes = []
    moves = ((-1, 0), (0, 1), (1, 0), (0, -1))
    if diagonal:
        moves += ((-1, -1), (-1, 1), (1, 1), (1, -1))
    for y, row in enumerate(a):
        for x, val in enumerate(row):
            if val == bg or (y, x) in seen:
                continue
            shape = [(y, x, val)]
            seen.add((y, x))
            for i, j, _ in shape:
                for dy, dx in moves:
                    r, c = i + dy, j + dx
                    if 0 <= r < h and 0 <= c < w and a[r][c] != bg and (r, c) not in seen:
                        seen.add((r, c))
                        shape.append((r, c, a[r][c]))
            shapes.append(sorted(shape))
    return sorted(shapes, key=lambda s: -len(s))


def _union(a, parts, mono):
    """Combine complementary fragments whose bounding boxes agree."""
    boxes = [_box(s) for s in parts]
    if len({(b - y, r - x) for y, x, b, r in boxes}) != 1:
        return None
    template = {}
    for shape, (y, x, _, _) in zip(parts, boxes):
        for i, j, v in shape:
            if mono and v != shape[0][2]:
                return None
            color = 1 if mono else v
            if template.setdefault((i - y, j - x), color) != color:
                return None
    out = [row[:] for row in a]
    for shape, (y, x, _, _) in zip(parts, boxes):
        for (dy, dx), v in template.items():
            out[y + dy][x + dx] = shape[0][2] if mono else v
    return out


def _local_sym(a, parts, bg, group):
    out = [row[:] for row in a]
    for shape in parts:
        if len(shape) < 3:
            continue
        y, x, b, r = _box(shape)
        piece = [[-1] * (r - x) for _ in range(b - y)]
        for i, j, v in shape:
            piece[i - y][j - x] = v
        result = _symmetry(piece, group, (0, 0, b - y, r - x))
        if result is None:
            continue
        for i, row in enumerate(result):
            for j, v in enumerate(row):
                if v >= 0 and out[y + i][x + j] == bg:
                    out[y + i][x + j] = v
    return out


def _matched(a, parts, bg, turns, minimum):
    """Register a complete object against partial copies, even split pins.

    Each proposed pose must agree with all colored cells it covers. More
    supporting pixels take precedence, then the original orientation.
    """
    h, w = _size(a)
    seed = parts[0]
    source = {(y, x) for y, x, _ in seed}
    anchors = defaultdict(list)
    for y, x, v in seed:
        anchors[v].append((y, x))
    pins = [
        (y, x, v)
        for shape in parts[1:]
        for y, x, v in shape
        if len(anchors[v]) == 1 or (minimum > 1 and 1 < len(anchors[v]) <= 6)
    ]
    if not pins or len(seed) * sum(len(anchors[v]) for _, _, v in pins) * len(turns) > 60000:
        return None
    candidates = []
    seen = set()
    for y, x, v in pins:
        for sy, sx in anchors[v]:
            for t in turns:
                ry, rx = _turn(sy, sx, t)
                dy, dx = y - ry, x - rx
                pose = (t, dy, dx)
                if pose in seen:
                    continue
                seen.add(pose)
                hits = []
                cells = []
                for i, j, color in seed:
                    r, c = _turn(i, j, t)
                    r += dy
                    c += dx
                    if not (0 <= r < h and 0 <= c < w) or (r, c) in source or a[r][c] not in (color, bg):
                        break
                    if a[r][c] == color:
                        hits.append((r, c))
                    cells.append((r, c, color))
                else:
                    if minimum <= len(hits) < len(seed):
                        candidates.append((-len(hits), pose, hits, cells))
    out = [row[:] for row in a]
    used = set()
    for _, _, hits, cells in sorted(candidates):
        if any(p in used for p in hits):
            continue
        if any(out[r][c] not in (color, bg) for r, c, color in cells):
            continue
        used.update(hits)
        for r, c, color in cells:
            out[r][c] = color
    return out


def _markers(parts):
    result = []
    for shape in parts:
        y, x, b, r = _box(shape)
        if r - x != b - y or (b - y) ** 2 != len(shape) or any(v != shape[0][2] for _, _, v in shape):
            return None
        result.append((y, x, b - y, shape[0][2]))
    return result


def _anchors(seed, markers):
    y, x, b, r = _box(seed)
    colors = defaultdict(list)
    for i, j, v in seed:
        colors[v].append((i, j))
    if all(len(colors[v]) == 1 for _, _, _, v in markers):
        yield "pin", [colors[v][0] for _, _, _, v in markers]
    singles = [loc[0] for loc in colors.values() if len(loc) == 1]
    if len(singles) == 1:
        yield "unique", [singles[0]] * len(markers)
    yield "center", [((y + b - 1) // 2, (x + r - 1) // 2)] * len(markers)
    yield "first", [seed[0][:2]] * len(markers)
    yield "origin", [(y, x)] * len(markers)


def _stamps(a, parts, bg, keys):
    # A scaled marker may be larger than the exemplar itself.
    irregular = [s for s in parts if _markers([s]) is None]
    if len(irregular) > 1:
        return
    seed = irregular[0] if irregular else parts[0]
    h, w = _size(a)
    markers = _markers([s for s in parts if s is not seed])
    if not markers or len(seed) * sum(k * k for _, _, k, _ in markers) > 4 * h * w:
        return
    major = Counter(v for _, _, v in seed).most_common(1)[0][0]
    tones = ["copy", "tint"]
    if any(v != major for _, _, v in seed):
        tones.extend(["body", "accent"])
    for anchor, locations in _anchors(seed, markers):
        for t in range(8):
            prefix = f"stamp-{anchor}-{t}-"
            if keys is not None and not any(key.startswith(prefix) for key in keys):
                continue
            stamps = []
            for (y, x, k, mark), (sy, sx) in zip(markers, locations):
                for i, j, v in seed:
                    dy, dx = _turn(i - sy, j - sx, t)
                    for r in range(max(0, y + k * dy), min(h, y + k * (dy + 1))):
                        for c in range(max(0, x + k * dx), min(w, x + k * (dx + 1))):
                            stamps.append((r, c, v, mark))
            for tone, base in product(tones, ("keep", "move", "clean")):
                name = f"{prefix}{tone}-{base}"
                if keys is not None and name not in keys:
                    continue
                if base == "keep":
                    out = [row[:] for row in a]
                else:
                    out = [[bg] * w for _ in range(h)]
                    if base == "clean":
                        for i, j, v in seed:
                            out[i][j] = v
                for i, j, v, m in stamps:
                    tint = (
                        tone == "tint" or (tone == "body" and v == major) or (tone == "accent" and v != major)
                    )
                    out[i][j] = m if tint else v
                yield name, out


def _object_rules(a, parts, bg, keys):
    if not parts or len(parts[0]) < 2:
        return
    for name, group in _GROUPS:
        key = f"local-{name}"
        if keys is None or key in keys:
            yield key, _local_sym(a, parts, bg, group)
    if len(parts) < 2:
        return
    for mono in (False, True):
        key = "union-tint" if mono else "union"
        if keys is None or key in keys:
            yield key, _union(a, parts, mono)
    if len(parts[0]) == len(parts[1]):
        yield from _stamps(a, parts, bg, keys)
        return
    for rotations, minimum in product((1, 4, 8), (2, 1)):
        key = f"register-{rotations}-{minimum}"
        if keys is None or key in keys:
            turns = (0, 3, 5, 6) if rotations == 4 else tuple(range(rotations))
            yield key, _matched(a, parts, bg, turns, minimum)
    yield from _stamps(a, parts, bg, keys)


def _objects(demos, query):
    inputs = [a for a, _ in demos] + [query]
    modes = tuple(_mode(a) for a in inputs)
    seen = set()
    for backgrounds in (modes, (0,) * len(inputs)):
        for diag in (False, True):
            parts = [_components(a, bg, diag) for a, bg in zip(inputs, backgrounds)]
            signature = (backgrounds, tuple(tuple(tuple(s) for s in shapes) for shapes in parts))
            if signature in seen:
                continue
            seen.add(signature)
            keys = None
            for (a, b), shapes, bg in zip(demos, parts, backgrounds):
                keys = {name for name, out in _object_rules(a, shapes, bg, keys) if out == b}
                if not keys:
                    break
            if keys:
                for name, out in _object_rules(query, parts[-1], backgrounds[-1], keys):
                    if out is not None:
                        suffix = "mode" if backgrounds == modes else "zero"
                        yield f"{name}/{suffix}/{'8' if diag else '4'}", out


def proposals(demos: list[tuple[Grid, Grid]], query: Grid) -> list[dict]:
    """Return up to three distinct predictions from exactly fitted rules."""
    if not demos or all(a == b for a, b in demos):
        return []
    same = all(_size(a) == _size(b) for a, b in demos)
    methods = [_patterns(demos, query, same)]
    if same:
        methods.append(_objects(demos, query))
    answers = []
    for family in methods:
        for name, out in family:
            if out == query or any(ans["output"] == out for ans in answers):
                continue
            answers.append({"rule": "motifs/" + name, "output": out})
            if len(answers) == 3:
                return answers
    return answers
