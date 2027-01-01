"""Infer one run transformation for every row, or one for every column.

The active points of a line may be grouped by contact or colour. Boundaries
are hard edges unless a program explicitly rotates around them. Programs
leave entirely background lines alone. Only demonstrations determine which
programs survive before applying them to a new line.
"""

from collections import Counter
from itertools import chain, groupby


def _grid(data):
    if not isinstance(data, (list, tuple)) or not 1 <= len(data) <= 30:
        raise ValueError("expected 1..30 rows")
    result = []
    for row in data:
        if (
            not isinstance(row, (list, tuple))
            or not 1 <= len(row) <= (128 if len(data) == 1 else 30)
            or (result and len(row) != len(result[0]))
            or any(type(cell) is not int or not 0 <= cell <= 9 for cell in row)
        ):
            raise ValueError("expected rectangular digit grids or a strip of at most 128 cells")
        result.append(tuple(row))
    return tuple(result)


def _transpose(g):
    return tuple(zip(*g, strict=True))


def _runs(line, bg, mono):
    """Half-open extents of non-background runs, in reading order."""
    for _, indices in groupby(range(len(line)), lambda i: line[i] if mono else line[i] != bg):
        start = next(indices)
        if line[start] != bg:
            yield start, max(indices, default=start) + 1


def _shift(line, step, bg):
    width = len(line)
    k = min(width, abs(step))
    if step < 0:
        return line[k:] + (bg,) * k
    return (bg,) * k + line[: width - k]


def _stamp(out, start, pattern):
    for i, cell in enumerate(pattern, start):
        if 0 <= i < len(out):
            out[i] = cell


def _objects(line, bg, parts):
    width = len(line)
    lengths = [end - start for start, end in parts]
    sizes = Counter(lengths)
    low, high = min(lengths), max(lengths)
    for name, keep in (
        ("longest", lambda n: n == high),
        ("shortest", lambda n: n == low),
        ("unique", lambda n: sizes[n] == 1),
        ("repeated", lambda n: sizes[n] > 1),
        ("islands", lambda n: n == 1),
        ("denoise", lambda n: n > 1),
    ):
        out = [bg] * width
        for a, b in parts:
            if keep(b - a):
                out[a:b] = line[a:b]
        yield name, tuple(out)
    flipped = list(line)
    majority = list(line)
    for a, b in parts:
        flipped[a:b] = line[a:b][::-1]
        majority[a:b] = [_mode(line[a:b])] * (b - a)
    yield "reverse-each", tuple(flipped)
    yield "vote", tuple(majority)
    for sign in (-1, 1):
        out = [bg] * width
        for a, b in parts:
            _stamp(out, a + sign * (b - a), line[a:b])
        yield f"stride/{sign}", tuple(out)
    for radius in (1, 2, 3):
        for direction in (-1, 0, 1):
            out = list(line)
            for a, b in parts:
                if b - a == 1:
                    left = a - radius if direction <= 0 else a
                    right = b + radius if direction >= 0 else b
                    _stamp(out, left, (line[a],) * (right - left))
            yield f"dilate/{radius}/{direction}", tuple(out)
    # Align copies of the longest example to the centres of isolated markers.
    a, b = parts[lengths.index(high)]
    sample = line[a:b]
    for tint in (False, True):
        out = list(line)
        for i, j in parts:
            if j - i == 1:
                pattern = (line[i],) * high if tint else sample
                _stamp(out, i - high // 2, pattern)
        yield "stamp/" + ("tint" if tint else "copy"), tuple(out)

    for reverse in (False, True):
        sorted_parts = sorted(parts, key=lambda p: p[1] - p[0], reverse=reverse)
        for gap in (0, 1):
            out = [bg] * width
            pos = 0
            for a, b in sorted_parts:
                _stamp(out, pos, line[a:b])
                pos += b - a + gap
            yield f"order/{int(reverse)}/{gap}", tuple(out)


def _anchor(line, bg, parts):
    """Treat one end or a singleton as a landmark for the other active cells."""
    if len(parts) < 2:
        return
    for selector, index in (
        ("short", min(range(len(parts)), key=lambda i: parts[i][1] - parts[i][0])),
        ("left", 0),
        ("right", len(parts) - 1),
    ):
        a, b = parts[index]
        movable = [(i, v) for i, v in enumerate(line) if v != bg and not a <= i < b]
        assert movable
        left, right = movable[0][0], movable[-1][0]
        anchor = [bg] * len(line)
        anchor[a:b] = line[a:b]
        for name, base in (("mirror", anchor), ("copy", line)):
            out = list(base)
            for i, v in movable:
                _stamp(out, a + b - 1 - i, (v,))
            yield f"{selector}/{name}", tuple(out)
        if left < a <= right:
            continue
        sign = 1 if right < a else -1
        distance = a - right - 1 if sign == 1 else left - b
        steps = [("touch", distance), ("clear", max(0, distance - 1)), ("own", right - left + 1)]
        steps.extend((f"towards/{k}", min(k, distance)) for k in range(1, 5))
        for name, n in steps:
            out = anchor.copy()
            for i, v in movable:
                _stamp(out, i + sign * n, (v,))
            yield selector + "/" + name, tuple(out)
        out = list(line)
        for i in range(distance):
            start = right if sign == 1 else left
            out[start + sign * (i + 1)] = line[start]
        yield selector + "/extend", tuple(out)


def _mode(seq):
    return Counter(seq).most_common(1)[0][0]


def _variants(line, bg, surviving):
    width = len(line)
    yield "identity", line
    yield "reverse", line[::-1]
    if surviving is not None and all(k in ("identity", "reverse") for k in surviving):
        return
    if surviving is not None and all(k.startswith(("shift/", "rotate/")) for k in surviving):
        for name in surviving:
            kind, value = name.split("/")
            step = int(value)
            if abs(step) < width:
                yield name, _shift(line, step, bg) if kind == "shift" else line[-step:] + line[:-step]
        return
    active = tuple(v for v in line if v != bg)
    counts = Counter(active)
    start = next(i for i, v in enumerate(line) if v != bg)
    end = width - next(i for i, v in enumerate(reversed(line)) if v != bg)
    span = line[start:end]
    yield "flip-span", line[:start] + span[::-1] + line[end:]
    yield "span", span
    yield "active", active
    yield "compress", tuple(k for k, _ in groupby(line))
    yield "pack-left", active + (bg,) * (width - len(active))
    yield "pack-right", (bg,) * (width - len(active)) + active
    yield "align-left", _shift(line, -start, bg)
    yield "align-right", _shift(line, width - end, bg)
    for direction in (-1, 1):
        yield f"span-step/{direction}", _shift(line, direction * len(span), bg)

    for strategy, choose in (("common", max), ("rare", min)):
        ink = choose(counts, key=counts.get)
        yield "mask/" + strategy, tuple(ink if v != bg else bg for v in line)
        yield "filter/" + strategy, tuple(ink if v == ink else bg for v in line)
        yield "solid/" + strategy, line[:start] + (ink,) * len(span) + line[end:]
    for name, values in (("left", line), ("right", line[::-1])):
        last = bg
        joined = list(values)
        for i, v in enumerate(values):
            if v != bg:
                last = v
            joined[i] = last
        completed = tuple(joined) if name == "left" else tuple(reversed(joined))
        yield "extend/" + name, completed
        yield "join/" + name, line[:start] + completed[start:end] + line[end:]
    linked = list(line)
    for ink in counts:
        lo = line.index(ink)
        hi = width - line[::-1].index(ink)
        linked[lo:hi] = [ink] * (hi - lo)
    yield "connect-colours", tuple(linked)
    for gap in (0, 1, 2, 3):
        period = span + (bg,) * gap
        yield f"repeat/{gap}", tuple(period[(i - start) % len(period)] for i in range(width))
    # Infer a shortest repeat with two observed occurrences of its first cell.
    for k in range(1, len(span)):
        if span[k:] == span[:-k]:
            yield "periodic", tuple(span[(i - start) % k] for i in range(width))
            break
    for mono in (False, True):
        kind = "colour" if mono else "contact"
        if surviving is not None and not any(k.startswith(kind + "/") for k in surviving):
            continue
        parts = list(_runs(line, bg, mono))
        for name, out in chain(_objects(line, bg, parts), _anchor(line, bg, parts)):
            yield kind + "/" + name, out
    if surviving is not None and not any(k.startswith(("shift/", "rotate/")) for k in surviving):
        return
    for k in range(1, width):
        yield f"shift/{k}", _shift(line, k, bg)
        yield f"shift/{-k}", _shift(line, -k, bg)
        yield f"rotate/{k}", line[-k:] + line[:-k]
        yield f"rotate/{-k}", line[k:] + line[:k]


def _palette(lines, query, bg, mono):
    """Learn a common repainting table indexed by the length of a run."""
    table = {}
    for src, dst in lines:
        if len(src) != len(dst) or any(x == bg and y != bg for x, y in zip(src, dst, strict=True)):
            return
        for a, b in _runs(src, bg, mono):
            if len(set(dst[a:b])) != 1 or table.setdefault(b - a, dst[a]) != dst[a]:
                return
    result = []
    for src in query:
        out = list(src)
        for a, b in _runs(src, bg, mono):
            if b - a not in table:
                return
            out[a:b] = [table[b - a]] * (b - a)
        result.append(tuple(out))
    yield "paint-size/" + ("colour" if mono else "contact"), tuple(result)


def _fit(lines, query, bg):
    surviving = None
    for src, dst in lines:
        if all(v == bg for v in src):
            if src != dst:
                return
            continue
        matches = {name: None for name, out in _variants(src, bg, surviving) if out == dst}
        if surviving is None:
            surviving = matches
        else:
            surviving = {name: None for name in surviving if name in matches}
        if not surviving:
            break
    if surviving:
        answers = {name: [] for name in surviving}
        for src in query:
            if all(v == bg for v in src):
                for outputs in answers.values():
                    outputs.append(src)
                continue
            for name, out in _variants(src, bg, surviving):
                if name in answers:
                    answers[name].append(out)
        for name, out in answers.items():
            if len(out) == len(query) and len(set(map(len, out))) == 1:
                yield name, tuple(out)
    for mono in (False, True):
        yield from _palette(lines, query, bg, mono)


def proposals(demos, query):
    """Apply each surviving program to all query rows or columns. Preserve search order."""
    if not isinstance(demos, (list, tuple)) or not 1 <= len(demos) <= 10:
        raise ValueError("expected 1..10 demonstrations")
    pairs = []
    for pair in demos:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("expected pairs of grids")
        pairs.append((_grid(pair[0]), _grid(pair[1])))
    q = _grid(query)
    found = {}
    for axis, view in (("rows", lambda g: g), ("columns", _transpose)):
        oriented = [(view(g), view(t)) for g, t in pairs]
        if any(len(g) != len(t) for g, t in oriented) or all(len(g[0]) == 1 for g, _ in oriented):
            continue
        lines = dict.fromkeys(pair for g, t in oriented for pair in zip(g, t, strict=True))
        background = _mode(chain.from_iterable(src for src, _ in lines))
        for bg in dict.fromkeys((0, background)):
            for name, answer in _fit(lines, view(q), bg):
                result = view(answer)
                if len(result) > 30 or len(result[0]) > (128 if len(result) == 1 else 30):
                    continue
                found.setdefault(result, dict(rule=f"{axis}/{bg}/{name}", output=list(map(list, result))))
                if len(found) == 3:
                    return list(found.values())
    return list(found.values())
