"""Read the paired arrows and slide each dot within its matching enclosure."""


def _directions(grid):
    """A solid rectangular legend contains two parallel arrows with red tips."""
    h, w = len(grid), len(grid[0])
    unseen = {(i, j) for i in range(h) for j in range(w) if grid[i][j]}
    directions = {}
    while unseen:
        component = [unseen.pop()]
        for i, j in component:
            for p in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
                if p in unseen:
                    unseen.remove(p)
                    component.append(p)
        tips = [(i, j) for i, j in component if grid[i][j] == 2]
        if len(tips) != 2:
            continue
        top = min(i for i, _ in component)
        bottom = max(i for i, _ in component)
        left = min(j for _, j in component)
        right = max(j for _, j in component)
        if len(component) != (bottom - top + 1) * (right - left + 1):
            continue
        wall = grid[top][left]
        shafts = {(i, j) for i, j in component if grid[i][j] not in (wall, 2)}
        if len(shafts) != 4:
            continue
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if shafts == {(i - step * dr, j - step * dc) for i, j in tips for step in (1, 2)}:
                    directions[wall] = dr, dc
    return directions


def slide_dots(grid):
    directions = _directions(grid)
    if not directions:
        return None
    h, w = len(grid), len(grid[0])
    dots = []
    for r, row in enumerate(grid):
        for c, value in enumerate(row):
            if value != 4:
                continue
            wall = next((v for v in row[c + 1 :] if v not in (0, 4)), None)
            if wall not in directions:
                return None
            dr, dc = directions[wall]
            dots.append((r * dr + c * dc, r, c, dr, dc))

    result = [row[:] for row in grid]
    for _, r, c, dr, dc in sorted(dots, reverse=True):
        result[r][c] = 0
        for _ in range(max(h, w)):
            nr, nc = r + dr, c + dc
            if not (0 <= nr < h and 0 <= nc < w) or result[nr][nc]:
                break
            # A diagonal step needs clearance around the corner of the wall.
            if dr and dc and (grid[nr][c] not in (0, 4) or grid[r][nc] not in (0, 4)):
                break
            r, c = nr, nc
        result[r][c] = 4
    return result


RULES = {"32": slide_dots}
