"""Propagate each reservoir's majority color to a central voting square."""

from collections import Counter, defaultdict


def color_circuit(grid):
    height, width = len(grid), len(grid[0])
    counts = Counter(value for row in grid for value in row)
    if len(counts) != 4:
        return None
    background = counts.most_common(1)[0][0]

    # Wires are one cell wide except for a single solid 3x3 junction.
    squares = defaultdict(list)
    for r in range(1, height - 1):
        for c in range(1, width - 1):
            color = grid[r][c]
            if color != background and all(
                grid[i][j] == color for i in range(r - 1, r + 2) for j in range(c - 1, c + 2)
            ):
                squares[color].append((r, c))

    for wire, centers in squares.items():
        if len(centers) != 1:
            continue
        row, col = centers[0]
        pending = {
            (i, j)
            for i, line in enumerate(grid)
            for j, color in enumerate(line)
            if color != background and max(abs(i - row), abs(j - col)) > 1
        }
        result = [line[:] for line in grid]
        votes = Counter()
        while pending:
            component = [pending.pop()]
            sources = Counter()
            paths = []
            contacts = 0
            for i, j in component:
                if grid[i][j] == wire:
                    paths.append((i, j))
                else:
                    sources[grid[i][j]] += 1
                for x, y in ((i - 1, j), (i + 1, j), (i, j - 1), (i, j + 1)):
                    if (x, y) in pending:
                        pending.remove((x, y))
                        component.append((x, y))
                    elif max(abs(x - row), abs(y - col)) == 1:
                        contacts += 1
            if not sources or not paths or not contacts:
                break
            winner, count = sources.most_common(1)[0]
            if 2 * count <= sum(sources.values()):
                break
            for i, j in paths:
                result[i][j] = winner
            # Each incoming wire gets one vote, regardless of reservoir area.
            votes[winner] += contacts
        else:
            if votes:
                winner, count = votes.most_common(1)[0]
                if 2 * count > sum(votes.values()):
                    result[row][col] = winner
                    return result
    return None


RULES = {"30": color_circuit}
