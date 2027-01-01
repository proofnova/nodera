"""Deterministic, synthetic grid pairs constructed from geometric parameters."""

from collections.abc import Iterator
from hashlib import sha256

Grid = list[list[int]]
Pair = tuple[Grid, Grid]
Task = tuple[str, int, list[Pair], list[Pair]]


class _Draw:
    """Stream SHA-256 counter blocks with rejection sampling for closed intervals."""

    def __init__(self, seed: str) -> None:
        self.key = sha256(seed.encode("utf-8")).digest()
        self.block = b""
        self.offset = 0
        self.counter = 0

    def __call__(self, low: int, high: int) -> int:
        span = high - low + 1
        if not 1 <= span <= 65536:
            raise ValueError("Invalid draw interval")
        while True:
            if self.offset == len(self.block):
                self.block = sha256(self.key + self.counter.to_bytes(8, "big")).digest()
                self.counter += 1
                self.offset = 0
            value = int.from_bytes(self.block[self.offset : self.offset + 2], "big")
            self.offset += 2
            if value < 65536 - 65536 % span:
                return low + value % span

    def colors(self, count: int) -> list[int]:
        available = list(range(10))
        return [available.pop(self(0, len(available) - 1)) for _ in range(count)]


def _orient(grid: Grid, flip: bool, transpose: bool) -> Grid:
    rows = grid[::-1] if flip else grid
    return [list(col) for col in zip(*rows, strict=True)] if transpose else rows


def _hinges(draw: _Draw, attached: bool) -> Pair:
    bg, wall = draw.colors(2)
    height, width = draw(9, 28), draw(9, 30)
    row = draw(3, height - 4)
    gap = draw(3, width - 6)
    source = [[bg] * width for _ in range(height)]
    source[row] = [wall] * width
    source[row][gap : gap + 3] = [bg] * 3
    target = [line[:] for line in source]
    if attached:
        target[row][gap : gap + 3] = [wall] * 3
    hinge, step = (gap - 1, 1) if draw(0, 1) else (gap + 3, -1)
    side = 1 if draw(0, 1) else -1
    for distance in (1, 2) if attached else (2, 3):
        source[row + side * distance][hinge + step * distance] = wall
    vertical = bool(draw(0, 1))
    return _orient(source, False, vertical), _orient(target, False, vertical)


def _frames(draw: _Draw) -> Pair:
    bg, first, second = draw.colors(3)
    heights = [2 * draw(2, 5) + 1 for _ in range(2)]
    widths = [draw(8, 12) for _ in range(2)]
    stacked = bool(draw(0, 1))
    gap = draw(2, 4)
    if stacked:
        height = draw(sum(heights) + gap + 2, 30)
        width = draw(max(widths) + 7, 30)
        top = draw(1, height - sum(heights) - gap - 1)
        tops = [top, top + heights[0] + gap]
        lefts = [draw(1, width - w - 1) for w in widths]
    else:
        height = draw(max(heights) + 7, 30)
        width = draw(sum(widths) + gap + 2, 30)
        left = draw(1, width - sum(widths) - gap - 1)
        tops = [draw(1, height - h - 1) for h in heights]
        lefts = [left, left + widths[0] + gap]

    source = [[bg] * width for _ in range(height)]
    candidates = [(r, c) for r in range(height) for c in range(width)]
    placements = []
    for i, color in enumerate((first, second)):
        top, left = tops[i], lefts[i]
        bottom, right = top + heights[i] - 1, left + widths[i] - 1
        for row in range(top, bottom + 1):
            source[row][left] = source[row][right] = color
        for col in range(left, right + 1):
            source[top][col] = source[bottom][col] = color
        candidates = [
            (r, c) for r, c in candidates if not (top - 1 <= r <= bottom + 1 and left - 1 <= c <= right + 1)
        ]
        for k in range(1, draw(1, 3) + 1):
            placements.append(((top + bottom) // 2, right - 2 * k, color))

    target = [line[:] for line in source]
    for row, col, color in placements:
        target[row][col] = color
        y, x = candidates[draw(0, len(candidates) - 1)]
        source[y][x] = color
        candidates = [(r, c) for r, c in candidates if abs(r - y) > 1 or abs(c - x) > 1]
    return source, target


def _slides(draw: _Draw) -> Pair:
    count = draw(1, 3)
    height, width = draw(10, 30), draw(max(10, 5 * count + 1), 30)
    source = [[5 if draw(0, 8) == 0 else 7 for _ in range(width)] for _ in range(height)]
    source[draw(1, height - 2)][0] = 5
    target = [line[:] for line in source]
    cursor = 1
    for remaining in reversed(range(count)):
        depth = draw(2, min(5, height // 3))
        span = draw(2, 4)
        left = draw(cursor, width - 1 - span - 5 * remaining)
        cursor = left + span + 1
        for row in range(height):
            target[row][left : left + span] = [0 if row >= height - depth else 7] * span
            if row < depth:
                source[row][left : left + span] = [0] * span
        source[draw(depth, height - depth - 1)][left] = 5
        source[draw(height - depth, height - 1)][left + span - 1] = 5
    flip, transpose = bool(draw(0, 1)), bool(draw(0, 1))
    return _orient(source, flip, transpose), _orient(target, flip, transpose)


def _points(draw: _Draw) -> Pair:
    height, width = draw(16, 30), draw(16, 30)
    source = [[8] * width for _ in range(height)]
    target = [[8] * width for _ in range(height)]
    blocked_in, blocked_out = set(), set()
    # There are at least 16 * 14 valid starts. Each prior dot excludes
    # at most 9 + 9 neighbors and two cross-grid overlaps, for at most 11 dots.
    for color, dy, dx in ((7, -2, 0), (2, 0, -2), (9, 2, 0), (1, 0, 1)):
        for _ in range(draw(1, 3)):
            choices = [
                (r, c)
                for r in range(max(0, -dy), min(height, height - dy))
                for c in range(max(0, -dx), min(width, width - dx))
                if (r, c) not in blocked_in
                and (r + dy, c + dx) not in blocked_out
                and target[r][c] == 8
                and source[r + dy][c + dx] == 8
            ]
            y, x = choices[draw(0, len(choices) - 1)]
            source[y][x] = target[y + dy][x + dx] = color
            for blocked, row, col in ((blocked_in, y, x), (blocked_out, y + dy, x + dx)):
                blocked.update((row + dr, col + dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1))
    return source, target


def cases(seed: str) -> Iterator[Task]:
    """Yield 32 tasks per family, drawing fresh parameters on duplicate inputs."""
    draw = _Draw(seed)
    seen = set()
    for family in ("hinges", "frames", "slides", "points"):
        for index in range(32):
            pairs = []
            first_attached = bool(draw(0, 1)) if family == "hinges" else False
            for slot in range(5):
                while True:
                    if family == "hinges":
                        pair = _hinges(draw, (True, False, True, first_attached, not first_attached)[slot])
                    elif family == "frames":
                        pair = _frames(draw)
                    elif family == "slides":
                        pair = _slides(draw)
                    else:
                        pair = _points(draw)
                    key = tuple(tuple(line) for line in pair[0])
                    if key not in seen:
                        seen.add(key)
                        pairs.append(pair)
                        break
            yield family, index, pairs[:3], pairs[3:]
