"""A strict majority protects human choices without assigning its answer to dissenters."""

from collections import Counter
from typing import NamedTuple

Grid = tuple[tuple[int, ...], ...]


class Selection(NamedTuple):
    plurality: Grid
    votes: int
    action: str
    personal: tuple[Grid, ...]
    group: Grid


def _grid(value):
    if (
        not isinstance(value, (tuple, list))
        or not value
        or not all(
            isinstance(row, (tuple, list))
            and row
            and len(row) == len(value[0])
            and all(type(cell) is int and 0 <= cell <= 9 for cell in row)
            for row in value
        )
    ):
        raise ValueError("expected a rectangular integer grid")
    return tuple(map(tuple, value))


def choose(program, answers):
    """One proposed grid or None, plus one first grid per person, in submission order."""
    people = tuple(map(_grid, answers))
    if not people:
        raise ValueError("expected at least one human response")
    counts = Counter(people)
    mode = min(counts, key=lambda grid: (-counts[grid], grid))
    votes = counts[mode]
    if program is None:
        return Selection(mode, votes, "abstained", people, mode)
    prediction = _grid(program)
    if votes * 2 > len(people):
        return Selection(mode, votes, "protected", people, mode)
    return Selection(mode, votes, "override", (prediction,) * len(people), prediction)


def criteria(
    *,
    personal_gain,
    personal_losses,
    original_losses,
    plurality_gain,
    plurality_losses,
    original_plurality_losses,
):
    """Use the unrounded equal-task gain and raw counts for one complete split."""
    return dict(
        personal_met=personal_gain > 0 and personal_losses < original_losses,
        plurality_met=plurality_gain >= 1 and plurality_losses <= original_plurality_losses,
    )
