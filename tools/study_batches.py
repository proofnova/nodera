"""Rerun the four-process study with one assignment per generation for both arms."""

import sys
from pathlib import Path

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nodera import batched_pool, batches
from nodera.comparison import _read
from tools import study_frontierclock, study_workers


def check_sources():
    study_workers.check_sources()
    _read(Path(batched_pool.__file__), batches.BATCH_SHA256)


def trial(workers, family, seed, arm):
    if arm == "ledger":
        return study_workers.trial(workers, family, seed, arm)
    return study_workers.trial(workers, family, seed, arm, run=batched_pool.run, score=batches.score)


def reference_trial(family, seed, arm, *, reference):
    if arm == "ledger":
        return study_frontierclock.trial(family, seed, arm, reference=reference)
    return trial(None, family, seed, arm)


def measure():
    return study_workers.measure(
        audit=batches, trial=trial, reference_trial=reference_trial, check_sources=check_sources
    )


def replay(root):
    return study_workers.replay(
        root,
        study="batches",
        audit=batches,
        trial=trial,
        reference_trial=reference_trial,
        check_sources=check_sources,
    )


def main(argv=None):
    return study_workers.main(argv, study="batches", measure=measure, replay=replay)


if __name__ == "__main__":
    sys.exit(main())
