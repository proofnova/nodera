"""Learn small, exact programs over segmented grids.

The hypotheses include extracting a distinguished object, painting regions by
object attributes, and making tallies. A segmentation, selector, rendering
operation and palette are shared by all examples. No task data is stored.
"""

from collections import Counter, defaultdict
from functools import cached_property
from itertools import chain

_FOUR = ((-1, 0), (0, -1), (0, 1), (1, 0))
_EIGHT = _FOUR + ((-1, -1), (-1, 1), (1, -1), (1, 1))
_KEEP = -1


def _mode(items):
    counts = Counter(items)
    return max(counts, key=counts.get, default=_KEEP)


def _bits(indices):
    value = 0
    for index in indices:
        value |= 1 << index
    return value


def _indices(bits):
    while bits:
        low = bits & -bits
        yield low.bit_length() - 1
        bits ^= low


def _rectangle(width, top, left, bottom, right):
    if top > bottom or left > right:
        return 0
    row = ((1 << (right - left + 1)) - 1) << left
    return sum(row << (r * width) for r in range(top, bottom + 1))


def _freeze(grid):
    return tuple(tuple(row) for row in grid)


def _turn(grid, transform):
    if transform & 4:
        grid = tuple(zip(*grid))
    if transform & 2:
        grid = grid[::-1]
    if transform & 1:
        grid = tuple(row[::-1] for row in grid)
    return grid


def _components(grid, bg, kind, steps):
    """Return bit sets of cells in deterministic scan order."""
    h, w = len(grid), len(grid[0])
    if kind in ("color", "foreground"):
        groups = defaultdict(int)
        for i, color in enumerate(chain.from_iterable(grid)):
            if color != bg:
                groups[color if kind == "color" else 0] |= 1 << i
        return tuple(groups.values())
    seen = set()
    result = []
    for r, row in enumerate(grid):
        for c, color in enumerate(row):
            if (color == bg) != (kind == "background") or (r, c) in seen:
                continue
            todo = [(r, c)]
            seen.add((r, c))
            bits = 0
            while todo:
                y, x = todo.pop()
                bits |= 1 << (y * w + x)
                for dy, dx in steps:
                    a, b = y + dy, x + dx
                    if not (0 <= a < h and 0 <= b < w) or (a, b) in seen:
                        continue
                    if grid[a][b] == color or (kind == "mixed" and grid[a][b] != bg):
                        seen.add((a, b))
                        todo.append((a, b))
            result.append(bits)
    return tuple(result)


class _Object:
    def __init__(self, bits, grid, bg):
        h, w = len(grid), len(grid[0])
        cells = [divmod(i, w) for i in _indices(bits)]
        ys, xs = zip(*cells)
        t, left, b, r = min(ys), min(xs), max(ys), max(xs)
        self.bounds = t, left, b, r
        self.h, self.w = b - t + 1, r - left + 1
        self.bits = bits
        self.box = _rectangle(w, t, left, b, r)
        self.inner = _rectangle(w, t + 1, left + 1, b - 1, r - 1)
        self.outline = self.box ^ self.inner
        self.colors = Counter(grid[y][x] for y, x in cells)
        self.color = max(self.colors, key=self.colors.get)
        self.rare = min(self.colors, key=self.colors.get)
        self.area = len(cells)
        self.shape = tuple((y - t, x - left) for y, x in cells)
        self.touches = (t == 0) + (left == 0) + (b == h - 1) + (r == w - 1)
        self.center = grid[(b + t) // 2][(left + r) // 2]
        self.edge_distance = min(t, left, h - 1 - b, w - 1 - r)
        self.rim = 0
        self.perimeter = 0
        neighbors = []
        for y, x in cells:
            for dy, dx in _FOUR:
                a, k = y + dy, x + dx
                if not (0 <= a < h and 0 <= k < w):
                    self.perimeter += 1
                    continue
                bit = 1 << (a * w + k)
                if not bits & bit:
                    self.perimeter += 1
                    self.rim |= bit
                    if grid[a][k] != bg:
                        neighbors.append(grid[a][k])
        self.adjacent = _mode(neighbors)
        self.contact_colors = len(set(neighbors))
        self.inside = _mode(
            grid[i // w][i % w] for i in _indices(self.box & ~bits) if grid[i // w][i % w] != bg
        )

    def symmetries(self):
        """Recover exact reflections and a rotation/reflection invariant key."""
        base = self.shape
        y, x = self.h - 1, self.w - 1
        horizontal = tuple(sorted((r, x - c) for r, c in base))
        vertical = tuple(sorted((y - r, c) for r, c in base))
        rotated = tuple((y - r, x - c) for r, c in reversed(base))
        orientations = (base, horizontal, vertical, rotated)
        key = min(min(orientations), min(tuple(sorted((c, r) for r, c in shape)) for shape in orientations))
        return key, horizontal == base, vertical == base, rotated == base

    def holes(self):
        if self.w < 3 or self.h < 3 or self.area == self.w * self.h:
            return 0
        occupied = set(self.shape)
        holes = 0
        for y in range(self.h):
            for x in range(self.w):
                if (y, x) in occupied:
                    continue
                todo = [(y, x)]
                occupied.add((y, x))
                closed = True
                while todo:
                    a, b = todo.pop()
                    if a in (0, self.h - 1) or b in (0, self.w - 1):
                        closed = False
                    for dy, dx in _FOUR:
                        u, v = a + dy, b + dx
                        if 0 <= u < self.h and 0 <= v < self.w and (u, v) not in occupied:
                            todo.append((u, v))
                            occupied.add((u, v))
                holes += closed
        return holes


def _relations(obj, objects):
    t, left, b, r = obj.bounds
    nearest = _KEEP
    distance = 100
    contains = inside = aligned = 0
    for other in objects:
        if obj is other:
            continue
        y, x, u, v = other.bounds
        contains += t < y and left < x and b > u and r > v
        inside += y < t and x < left and u > b and v > r
        aligned += t + b == y + u or left + r == x + v
        gap = max(0, y - b, t - u) + max(0, x - r, left - v)
        if gap < distance:
            distance, nearest = gap, other.color
    return contains, inside, aligned, distance, nearest


class _Scene:
    def __init__(self, grid, target, bg, components):
        self.grid = grid
        self.h, self.w = len(grid), len(grid[0])
        self.flat = tuple(chain.from_iterable(grid))
        self.bg = bg
        self.objects = [_Object(bits, grid, bg) for bits in components]
        self.foreground = _mode(c for c in self.flat if c != bg)
        self.target = target
        if target is not None and (len(target), len(target[0])) == (self.h, self.w):
            self.out = tuple(chain.from_iterable(target))
            self.change = _bits(i for i, c in enumerate(self.out) if self.flat[i] != c)
            self.paint = defaultdict(int)
            for i, c in enumerate(self.out):
                self.paint[c] |= 1 << i

    @cached_property
    def properties(self):
        objs = self.objects
        # Feature order is a simplicity prior in otherwise ambiguous scenes.
        raw = {
            "area": [o.area for o in objs],
            "box": [o.h * o.w for o in objs],
            "holes": [o.holes() for o in objs],
            "sides": [o.touches for o in objs],
            "solid": [o.box == o.bits for o in objs],
            "square": [o.h == o.w for o in objs],
            "frame": [o.bits == o.outline for o in objs],
            "width": [o.w for o in objs],
            "height": [o.h for o in objs],
            "colors": [len(o.colors) for o in objs],
            "contacts": [o.contact_colors for o in objs],
            "filled": [o.inside != _KEEP for o in objs],
            "density": [o.area / (o.w * o.h) for o in objs],
            "perimeter": [o.perimeter for o in objs],
            "color": [o.color for o in objs],
            "edge-distance": [o.edge_distance for o in objs],
            "top": [o.bounds[0] for o in objs],
            "left": [o.bounds[1] for o in objs],
            "bottom": [o.bounds[2] for o in objs],
            "right": [o.bounds[3] for o in objs],
            "orientation": [(o.w > o.h) - (o.w < o.h) for o in objs],
        }
        sym = [o.symmetries() for o in objs]
        for i, name in enumerate(("lr", "ud", "half-turn"), 1):
            raw[name] = [s[i] for s in sym]
        for name, keys in (
            ("shape", [o.shape for o in objs]),
            ("congruence", [s[0] for s in sym]),
            ("color", raw["color"]),
            ("size", raw["area"]),
        ):
            counts = Counter(keys)
            raw[name + "-frequency"] = [counts[k] for k in keys]
        histogram = Counter(self.flat)
        raw["pixel-frequency"] = [histogram[o.color] for o in objs]
        if len(objs) <= 64:
            rel = [_relations(o, objs) for o in objs]
            for i, name in enumerate(("contains", "enclosed", "aligned", "distance", "nearest-color")):
                raw[name] = [v[i] for v in rel]
        for name in ("area", "box", "width", "height", "top", "left"):
            ranks = {key: i for i, key in enumerate(sorted(set(raw[name])))}
            raw[name + "-rank"] = [ranks[key] for key in raw[name]]
        raw["shape"] = [o.shape for o in objs]
        raw["congruence"] = [s[0] for s in sym]
        return raw


def _selectors(scenes):
    """Generate masks once, collapsing equivalent predicates on all scenes."""
    shared = [k for k in scenes[0].properties if all(k in s.properties for s in scenes)]
    masks = tuple((1 << len(s.objects)) - 1 for s in scenes)
    seen = {masks}
    yield 0, "all", masks
    for name in shared:
        if name in ("shape", "congruence", "nearest-color") or name.endswith("-rank"):
            continue
        values = [s.properties[name] for s in scenes]
        if name != "color":
            for tag, fn in (("largest", max), ("smallest", min)):
                chosen = tuple(
                    _bits(i for i, v in enumerate(vs) if v == key) for vs in values for key in [fn(vs)]
                )
                if chosen not in seen:
                    seen.add(chosen)
                    score = (
                        1
                        if name
                        in (
                            "area",
                            "box",
                            "holes",
                            "sides",
                            "colors",
                            "shape-frequency",
                            "congruence-frequency",
                        )
                        else 2
                    )
                    yield score, tag + "-" + name, chosen
        if name in (
            "color",
            "area",
            "holes",
            "sides",
            "width",
            "height",
            "colors",
            "contacts",
            "orientation",
            "contains",
            "enclosed",
            "shape-frequency",
            "color-frequency",
        ):
            keys = sorted(set(chain.from_iterable(values[:-1])))
            for key in keys[:12]:
                chosen = tuple(_bits(i for i, v in enumerate(vs) if v == key) for vs in values)
                for inverse in (False, True):
                    selection = tuple(m ^ c for m, c in zip(masks, chosen)) if inverse else chosen
                    if any(selection) and selection not in seen:
                        seen.add(selection)
                        yield (
                            (2 if name == "color" else 3) + inverse,
                            ("except-" if inverse else "by-") + name,
                            selection,
                        )


def _crop(s, obj, how):
    t, left, b, r = obj.bounds
    if how == "interior":
        t, left, b, r = t + 1, left + 1, b - 1, r - 1
        if t > b or left > r:
            return ()
    if how in ("crop", "interior"):
        return tuple(row[left : r + 1] for row in s.grid[t : b + 1])
    if how == "isolate":
        return tuple(
            tuple(s.grid[y][x] if obj.bits & (1 << (y * s.w + x)) else s.bg for x in range(left, r + 1))
            for y in range(t, b + 1)
        )
    return tuple(
        tuple(obj.color if obj.bits & (1 << (y * s.w + x)) else s.bg for x in range(left, r + 1))
        for y in range(t, b + 1)
    )


def _palette(views, targets):
    """Fit one consistent substitution. Unseen colors keep their value."""
    mapping = {}
    for view, target in zip(views, targets):
        for a, b in zip(chain.from_iterable(view), chain.from_iterable(target)):
            if mapping.setdefault(a, b) != b:
                return None
    return {a: b for a, b in mapping.items() if a != b}


def _extractions(scenes, selectors, add):
    targets = [s.target for s in scenes[:-1]]
    dims = [(len(t), len(t[0])) for t in targets]
    seen = set()
    for score, name, masks in selectors:
        if not all(m and m.bit_count() == 1 for m in masks):
            continue
        objs = [s.objects[m.bit_length() - 1] for s, m in zip(scenes, masks)]
        for how, penalty in (("crop", 0), ("isolate", 1), ("interior", 1), ("silhouette", 2)):
            adjust = 2 if how == "interior" else 0
            sizes = [(o.h - adjust, o.w - adjust) for o in objs[:-1]]
            normal = sizes == dims
            transpose = all((w, h) == d for (h, w), d in zip(sizes, dims))
            if not normal and not transpose:
                continue
            views = [_crop(s, o, how) for s, o in zip(scenes, objs)]
            if not views[-1] or tuple(views) in seen:
                continue
            seen.add(tuple(views))
            for tr in range(8):
                if not (transpose if tr & 4 else normal):
                    continue
                transformed = [_turn(view, tr) for view in views]
                mapping = _palette(transformed, targets)
                if mapping is None or (mapping and all(d == (1, 1) for d in dims)):
                    continue
                result = transformed[-1]
                if mapping:
                    result = tuple(tuple(mapping.get(c, c) for c in row) for row in result)
                add(
                    score + penalty + 2 * bool(tr) + 3 * bool(mapping),
                    f"{name}-{how}" + ("-oriented" if tr else "") + ("-recolored" if mapping else ""),
                    result,
                )


def _brush(s, o, kind):
    """Return cells to clear and cells to paint, both as integer masks."""
    t, left, b, r = o.bounds
    if kind == "object":
        return 0, o.bits
    if kind == "fill":
        return 0, o.box
    if kind == "gaps":
        return 0, o.box ^ o.bits
    if kind == "outline":
        return 0, o.outline
    if kind == "empty":
        return o.bits & ~o.outline, o.outline
    if kind == "inside":
        return 0, o.inner
    if kind == "rim":
        return 0, o.rim
    if kind == "corners":
        return 0, _bits(y * s.w + x for y in (t, b) for x in (left, r))
    if kind == "center":
        return 0, _rectangle(s.w, (t + b) // 2, (left + r) // 2, (t + b + 1) // 2, (left + r + 1) // 2)
    if kind == "rows":
        return 0, _rectangle(s.w, t, 0, b, s.w - 1) & ~o.bits
    if kind == "columns":
        return 0, _rectangle(s.w, 0, left, s.h - 1, r) & ~o.bits
    if kind == "surround":
        return 0, _rectangle(
            s.w, max(0, t - 1), max(0, left - 1), min(s.h - 1, b + 1), min(s.w - 1, r + 1)
        ) & ~o.box
    if kind == "cross":
        return 0, (_rectangle(s.w, t, 0, b, s.w - 1) | _rectangle(s.w, 0, left, s.h - 1, r)) & ~o.bits
    if kind in ("flip-lr", "flip-ud", "half-turn", "transpose", "clockwise", "counterclockwise"):
        swap = kind in ("transpose", "clockwise", "counterclockwise")
        height, width = (o.w, o.h) if swap else (o.h, o.w)
        if t + height > s.h or left + width > s.w:
            return 0, 0
        flip_y = kind in ("flip-ud", "half-turn", "counterclockwise")
        flip_x = kind in ("flip-lr", "half-turn", "clockwise")
        moved = 0
        for y, x in o.shape:
            if swap:
                y, x = x, y
            if flip_y:
                y = height - 1 - y
            if flip_x:
                x = width - 1 - x
            moved |= 1 << ((t + y) * s.w + left + x)
        return o.bits & ~moved, moved
    # Move the whole object to a side, keeping the same orientation.
    offset = {"up": -t * s.w, "down": (s.h - 1 - b) * s.w, "left": -left, "right": s.w - 1 - r}[kind]
    moved = o.bits << offset if offset >= 0 else o.bits >> -offset
    return o.bits & ~moved, moved


def _paint_result(scene, brushes, labels):
    flat = list(scene.flat)
    for (erase, paint), color in zip(brushes, labels):
        if color == _KEEP:
            continue
        for i in _indices(erase):
            flat[i] = scene.bg
        for i in _indices(paint):
            flat[i] = color
    return tuple(tuple(flat[i : i + scene.w]) for i in range(0, len(flat), scene.w))


def _labelings(scenes, brushes, selectors):
    """Infer which objects must be edited and which may be edited harmlessly.

    Every changed cell must be covered. Each selected brush is separately
    consistent with the final target, so even overlapping edits stay exact.
    """
    required, observed, allowed = [], [], []
    for scene, strokes in zip(scenes[:-1], brushes):
        cover = need = 0
        colors, possible = [], []
        for i, (erase, paint) in enumerate(strokes):
            cells = erase | paint
            if erase & ~scene.paint[scene.bg] or not paint:
                possible.append(_KEEP)
                colors.append(_KEEP)
                continue
            color = scene.out[(paint & -paint).bit_length() - 1]
            if paint & ~scene.paint[color]:
                possible.append(_KEEP)
                colors.append(_KEEP)
                continue
            possible.append(color)
            if cells & scene.change:
                need |= 1 << i
                cover |= cells
                colors.append(color)
            else:
                colors.append(_KEEP)
        if scene.change & ~cover:
            return
        required.append(need)
        observed.append(colors)
        allowed.append(possible)

    distinct = sorted(set(chain.from_iterable(observed)) - {_KEEP})
    if not distinct:
        return
    # A common color can also be defined relative to the scene or the object.
    sources = [
        ("background", lambda s, i, o: s.bg),
        ("own", lambda s, i, o: o.color),
        ("neighbor", lambda s, i, o: o.adjacent),
        ("interior", lambda s, i, o: o.inside),
        ("rare", lambda s, i, o: o.rare),
        ("foreground", lambda s, i, o: s.foreground),
        (
            "nearest",
            lambda s, i, o: s.properties["nearest-color"][i] if "nearest-color" in s.properties else _KEEP,
        ),
        ("center", lambda s, i, o: o.center),
    ]
    if len(distinct) == 1:
        sources.insert(2, ("fixed", lambda s, i, o: distinct[0]))
    for source, fn in sources:
        choices = [[fn(s, i, o) for i, o in enumerate(s.objects)] for s in scenes]
        options = [
            _bits(i for i, (c, d) in enumerate(zip(vals, ok)) if c == d and c != _KEEP)
            for vals, ok in zip(choices, allowed)
        ]
        if any(need & ~opt for need, opt in zip(required, options)):
            continue
        for score, name, masks in selectors:
            if all(
                need & ~mask == 0 and mask & ~opt == 0 for need, mask, opt in zip(required, masks, options)
            ):
                labels = tuple(c if masks[-1] & (1 << i) else _KEEP for i, c in enumerate(choices[-1]))
                if any(c == _KEEP and masks[-1] & (1 << i) for i, c in enumerate(labels)):
                    continue
                yield score + (source not in ("own", "background", "fixed")), f"{name}-{source}", labels

    # A property can determine multiple target colors, e.g. the rank by size.
    # Require complete feature coverage on the query, even for unchanged objects.
    for name in scenes[0].properties:
        if not all(name in s.properties for s in scenes):
            continue
        table = {}
        valid = True
        for scene, labels in zip(scenes, observed):
            for key, label in zip(scene.properties[name], labels):
                if table.setdefault(key, label) != label or len(table) > 10:
                    valid = False
                    break
            if not valid:
                break
        if valid and 1 < len(table) and all(k in table for k in scenes[-1].properties[name]):
            penalty = (
                3
                + int(name in ("left", "top", "bottom", "right", "shape", "congruence"))
                + (len(table) - 1) // 3
            )
            yield penalty, "by-" + name, tuple(table[k] for k in scenes[-1].properties[name])


_BRUSHES = (
    "object",
    "fill",
    "gaps",
    "inside",
    "outline",
    "empty",
    "rim",
    "corners",
    "center",
    "surround",
    "rows",
    "columns",
    "cross",
    "up",
    "down",
    "left",
    "right",
    "flip-lr",
    "flip-ud",
    "half-turn",
    "transpose",
    "clockwise",
    "counterclockwise",
)


def _can_paint(scene, kind):
    """Reject a geometry when it cannot account for every edited cell."""
    remaining = scene.change
    for o in scene.objects:
        erase, paint = _brush(scene, o, kind)
        if not paint or not (erase | paint) & remaining or erase & ~scene.paint[scene.bg]:
            continue
        color = scene.out[(paint & -paint).bit_length() - 1]
        if not paint & ~scene.paint[color]:
            remaining &= ~(erase | paint)
            if not remaining:
                return True
    return not remaining


def _can_extract(scene):
    """Check for an admissible size before computing relations and selectors."""
    height, width = len(scene.target), len(scene.target[0])
    for obj in scene.objects:
        if (obj.h, obj.w) in (
            (height, width),
            (width, height),
            (height + 2, width + 2),
            (width + 2, height + 2),
        ):
            return True
    return False


def _painting(scenes, selectors, kinds, add):
    seen = set()
    for kind in kinds:
        brushes = [tuple(_brush(s, o, kind) for o in s.objects) for s in scenes]
        signature = tuple(brushes)
        if signature in seen:
            continue
        seen.add(signature)
        results = set()
        for score, rule, labels in _labelings(scenes, brushes, selectors):
            if labels in results:
                continue
            results.add(labels)
            result = _paint_result(scenes[-1], brushes[-1], labels)
            add(score + int(kind != "object") + int(kind in _BRUSHES[9:]), f"{kind}-{rule}", result)


def _tallies(scenes, selectors, add):
    """Fit count strips, square grids, ordered color lists, or unary tallies."""
    targets = [s.target for s in scenes[:-1]]
    sizes = [(len(t), len(t[0])) for t in targets]
    if any(min(h, w) > 1 and h != w for h, w in sizes):
        return
    for score, name, masks in selectors:
        counts = [m.bit_count() for m in masks]
        if not all(counts) or max(counts) > 30:
            continue
        # With a single demonstrated count we cannot identify a counting rule
        # from a constant-color answer. Ordered color lists are still useful.
        groups = [[s.objects[i] for i in _indices(m)] for s, m in zip(scenes, masks)]
        for tag, dimensions in (
            ("row", lambda n: (1, n)),
            ("column", lambda n: (n, 1)),
            ("square", lambda n: (n, n)),
        ):
            if [dimensions(n) for n in counts[:-1]] != sizes:
                continue
            qh, qw = dimensions(counts[-1])
            if tag != "square":
                for order, key in (
                    ("scan", None),
                    ("left", lambda o: o.bounds[1]),
                    ("size", lambda o: -o.area),
                    ("color", lambda o: o.color),
                ):
                    colors = [tuple(o.color for o in (sorted(g, key=key) if key else g)) for g in groups]
                    if all(tuple(chain.from_iterable(t)) == cs for t, cs in zip(targets, colors)):
                        result = (colors[-1],) if tag == "row" else tuple((c,) for c in colors[-1])
                        add(2 + score + int(order != "scan"), f"{name}-{order}-{tag}", result)
            if len(set(counts[:-1])) < 2:
                continue
            shades = [t[0][0] for t in targets]
            if all(all(c == a for c in chain.from_iterable(t)) for t, a in zip(targets, shades)):
                if all(c == g[0].color for c, g in zip(shades, groups)):
                    color = groups[-1][0].color
                elif len(set(shades)) == 1:
                    color = shades[0]
                else:
                    continue
                add(3 + score, f"{name}-count-{tag}", ((color,) * qw,) * qh)

        if len(set(counts[:-1])) < 2 or len(set(sizes)) != 1:
            continue
        h, w = sizes[0]
        if max(counts) > h * w:
            continue
        for delta, order in enumerate(
            (
                list(range(h * w)),
                [i * w + i for i in range(min(h, w))],
                [y * w + x for x in range(w) for y in range(h)],
            )
        ):
            if max(counts) > len(order):
                continue
            inks = [t[0][0] for t in targets]
            if all(v == g[0].color for v, g in zip(inks, groups)):
                ink = groups[-1][0].color
            elif len(set(inks)) == 1:
                ink = inks[0]
            else:
                continue

            def draw(n, color, bg):
                flat = [bg] * (h * w)
                for i in order[:n]:
                    flat[i] = color
                return tuple(tuple(flat[i : i + w]) for i in range(0, len(flat), w))

            if all(draw(n, c, s.bg) == s.target for s, n, c in zip(scenes[:-1], counts, inks)):
                add(4 + score + bool(delta), f"{name}-tally", draw(counts[-1], ink, scenes[-1].bg))


def proposals(demos, query):
    """Return at most three distinct predictions ranked by program simplicity."""
    if not demos:
        return []
    grids = [_freeze(grid) for grid, _ in demos] + [_freeze(query)]
    targets = [_freeze(target) for _, target in demos] + [None]
    same_size = all((len(g), len(g[0])) == (len(t), len(t[0])) for g, t in zip(grids, targets[:-1]))
    if all(g == t for g, t in zip(grids, targets[:-1])):
        return []
    rankings = {}
    seen = set()
    modes = tuple(_mode(chain.from_iterable(g)) for g in grids)
    backgrounds = [modes]
    if any(modes) and all(any(0 in row for row in g) for g in grids):
        backgrounds.append((0,) * len(grids))
    for bg_cost, bgs in enumerate(backgrounds):
        for kind, steps, cost in (
            ("foreground", _FOUR, 0),
            ("mono", _FOUR, 0),
            ("mixed", _FOUR, 0),
            ("color", _FOUR, 1),
            ("mono", _EIGHT, 1),
            ("mixed", _EIGHT, 1),
            ("background", _FOUR, 0),
            ("background", _EIGHT, 1),
        ):
            partitions = tuple(_components(g, b, kind, steps) for g, b in zip(grids, bgs))
            signature = (bgs, partitions)
            if signature in seen or not all(partitions) or max(map(len, partitions)) > 120:
                continue
            seen.add(signature)
            scenes = []
            extract = True
            paint = _BRUSHES if same_size else ()
            tally = (
                not same_size
                and kind != "foreground"
                and all(min(len(t), len(t[0])) == 1 or len(t) == len(t[0]) for t in targets[:-1])
            )
            for g, t, b, p in zip(grids, targets, bgs, partitions):
                scene = _Scene(g, t, b, p)
                scenes.append(scene)
                if t is None:
                    break
                extract = extract and _can_extract(scene)
                if paint and scene.change:
                    paint = tuple(k for k in paint if _can_paint(scene, k))
                if not (extract or paint or tally):
                    break
            if not (extract or paint or tally):
                continue
            selectors = sorted(_selectors(scenes), key=lambda x: x[0])

            def add(score, rule, result):
                rank = (score + cost + bg_cost, int(result == grids[-1]))
                if result not in rankings or rank < rankings[result][0]:
                    rankings[result] = rank, "objects/" + kind + "-" + rule

            if extract:
                _extractions(scenes, selectors, add)
            if paint:
                _painting(scenes, selectors, paint, add)
            elif tally:
                _tallies(scenes, selectors, add)
    return [
        {"rule": rankings[g][1], "output": [list(row) for row in g]}
        for g in sorted(rankings, key=lambda grid: rankings[grid][0])[:3]
    ]
