"""Frozen choice rule for the offline first-answer archive experiment."""


def choose(machine, human):
    """Prefer a proposed first grid. None indicates abstention. Neither answer is graded here."""
    return human if machine is None else machine
