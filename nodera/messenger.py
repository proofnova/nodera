"""Render an offline snapshot from public events only, with no gateway or token in the page."""

import fcntl
import json
import os
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from .observatory import _digest


def render(events):
    template = files("nodera").joinpath("messenger.html").read_text(encoding="utf-8")
    for tag in ("style", "script"):
        template = template.replace(f"__{tag.upper()}_HASH__", _digest(template, tag))
    data = json.dumps(events, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    escaped = {ord(c): f"\\u{ord(c):04x}" for c in "<>&\u2028\u2029"}
    return template.replace("__EVENTS__", data.translate(escaped))


def snapshot(box):
    directory = box.directory
    target = directory / "index.html"
    # Only the snapshot is serialized. A publisher never waits for a network call here.
    fd = os.open(directory, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        with TemporaryDirectory(dir=directory, prefix=".snapshot-") as stage:
            temp = Path(stage) / target.name
            temp.write_text(render(box.list_events(limit=50)), encoding="utf-8")
            temp.replace(target)
    finally:
        os.close(fd)
    return target
