"""Private coordinator for the registered offline pilot. Never collect contact information."""

import hashlib
import json
import os
import re
import secrets
import stat
from collections import Counter
from pathlib import Path
from tempfile import NamedTemporaryFile

from . import academy, live
from .academy import require
from .runner import BusyError, exclusive

BANK = "46c9e872e93b3322f20b6c00ed22d902f9253badcf718ecdb1568d1556f74e7e"
STATES = ("complete", "declined", "incomplete", "excluded")
REASONS = ("prior_exposure", "repeat", "practice", "ineligible", "withdrawn", "protocol_deviation")
LIMIT = 4096


def add_arguments(cmd):
    mode = cmd.add_mutually_exclusive_group(required=True)
    for name, help_text in (
        ("init", "create a new private, empty pilot roster"),
        ("invite", "reserve the next position without contacting anyone"),
        ("record", "close a reserved position"),
        ("check", "validate the roster and report aggregate progress"),
    ):
        mode.add_argument("--" + name, type=Path, metavar="DIR", help=help_text)
    cmd.add_argument("--position", type=int, help="one-based invitation order")
    cmd.add_argument("--state", choices=STATES)
    cmd.add_argument("--reason", choices=REASONS, help="required only for exclusions")
    cmd.add_argument("--response", type=Path, help="one privately received, completed JSON response")
    cmd.add_argument(
        "--consented", action="store_true", help="confirm consent and eligibility for the import"
    )


def _path(path):
    require(
        ".." not in path.parts and all(not p.is_symlink() for p in (path, *path.parents)),
        "use a direct path without symlinks or parent traversal",
    )
    return path


def _private(path):
    info = path.lstat()
    require(
        stat.S_ISDIR(info.st_mode) and info.st_uid == os.geteuid() and not info.st_mode & 0o077,
        "expected a private directory owned by the current account",
    )


def _read(path, limit=8192):
    info = _path(path).lstat()
    require(
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit,
        "expected a small regular file without additional links",
    )
    require(info.st_uid == os.geteuid() and not info.st_mode & 0o077, "unsafe private file permissions")
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        require(os.path.samestat(info, os.fstat(fd)), "input changed while opening")
        data = stream.read(limit + 1)
    require(len(data) <= limit, "file too large")
    return data


def _encode(obj):
    return (json.dumps(obj, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def _save(root, roster):
    # An interrupted write cannot truncate the last accepted roster.
    raw = _encode(roster)
    with NamedTemporaryFile(dir=root, delete=False) as stream:
        temp = Path(stream.name)
        try:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
            stream.close()
            temp.replace(root / "roster.json")
        finally:
            temp.unlink(missing_ok=True)


def _validate(root, roster, design):
    require(type(roster) is dict and roster.keys() == {"version", "bank", "invitations"})
    require(
        type(roster["version"]) is int and roster["version"] == 1 and roster["bank"] == BANK == design["bank"]
    )
    rows = roster["invitations"]
    require(type(rows) is list and len(rows) <= LIMIT, "invalid roster length")
    states, exclusions = Counter(), Counter()
    codes, sessions, expected, patterns = set(), set(), set(), set()
    records = []
    for i, row in enumerate(rows, 1):
        require(
            type(row) is dict and row.keys() == {"position", "code", "state", "reason", "consented", "sha256"}
        )
        require(type(row["position"]) is int and row["position"] == i, "invitation order changed")
        code, state, reason = row["code"], row["state"], row["reason"]
        require(
            type(code) is str and re.fullmatch("[0-9a-f]{32}", code) and code not in codes,
            "invalid invitation code",
        )
        codes.add(code)
        require(state in ("open", *STATES) and row["consented"] is (state == "complete"))
        require(reason in REASONS if state == "excluded" else reason is None, "invalid exclusion reason")
        states[state] += 1
        require(states["complete"] + states["open"] <= live.TARGET, "too many reserved positions")
        if state == "excluded":
            exclusions[reason] += 1
        if state != "complete":
            require(row["sha256"] is None)
            continue
        name = code + ".json"
        expected.add(name)
        raw = _read(root / "sessions" / name)
        require(hashlib.sha256(raw).hexdigest() == row["sha256"], "response changed since intake")
        record = academy.loads(raw)
        live._validate(record, design)
        require(record["session"] not in sessions, "duplicate session")
        sessions.add(record["session"])
        patterns.add(_encode([record["mask"], record["responses"]]))
        records.append(record)
    require(
        {p.name for p in (root / "sessions").iterdir()} == expected, "unexpected or missing session files"
    )
    # Report collisions for independent review. Matching choices alone cannot identify a person.
    aggregate = dict(
        invitations=len(rows),
        **{k: states[k] for k in ("open", *STATES)},
        exclusion_reasons=dict(sorted(exclusions.items())),
    )
    return records, aggregate, len(records) - len(patterns)


def _import(root, roster, args, design):
    rows = roster["invitations"]
    if args.invite:
        require(len(rows) < LIMIT, "invitation limit reached")
        require(
            sum(row["state"] in ("open", "complete") for row in rows) < live.TARGET, "all positions reserved"
        )
        rows.append(
            dict(
                position=len(rows) + 1,
                code=secrets.token_hex(16),
                state="open",
                reason=None,
                consented=False,
                sha256=None,
            )
        )
        return None
    require(
        args.position is not None and 1 <= args.position <= len(rows) and args.state in STATES,
        "record requires a reserved position and outcome",
    )
    row = rows[args.position - 1]
    require(row["state"] == "open", "a closed position cannot be reused")
    complete = args.state == "complete"
    require(
        (args.response is not None) == complete and args.consented is complete,
        "only complete sessions require both a response and confirmed consent",
    )
    require((args.reason is not None) == (args.state == "excluded"), "give a reason only for exclusions")
    row.update(state=args.state, reason=args.reason, consented=complete)
    if not complete:
        return None
    data = academy.loads(_read(args.response))
    live._validate(data, design)
    raw = _encode(data)
    row["sha256"] = hashlib.sha256(raw).hexdigest()
    target = root / "sessions" / (row["code"] + ".json")
    fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    try:
        with os.fdopen(fd, "wb") as fp:
            fp.write(raw)
            fp.flush()
            os.fsync(fp.fileno())
    except BaseException:
        target.unlink(missing_ok=True)
        raise
    return target


def _load(root, design):
    require(
        {p.name for p in root.iterdir()} == {"roster.json", "sessions"},
        "unexpected private folder contents",
    )
    _private(root / "sessions")
    roster = academy.loads(_read(root / "roster.json", 1 << 20))
    records, counts, duplicates = _validate(root, roster, design)
    return roster, records, counts, duplicates


def _run(args):
    root = _path(args.init or args.invite or args.record or args.check)
    require(
        args.record
        or (
            all(v is None for v in (args.position, args.state, args.reason, args.response))
            and not args.consented
        ),
        "response and outcome options require --record",
    )
    design = live.bank()
    if args.init:
        root.mkdir(mode=0o700, parents=True, exist_ok=False)
    _private(root)
    with exclusive(root):
        if args.init:
            (root / "sessions").mkdir(mode=0o700)
            _save(root, dict(version=1, bank=BANK, invitations=[]))
        roster, records, counts, duplicates = _load(root, design)
        if args.invite or args.record:
            copied = _import(root, roster, args, design)
            try:
                records, counts, duplicates = _validate(root, roster, design)
                _save(root, roster)
            except BaseException:
                if copied:
                    copied.unlink(missing_ok=True)
                raise
    result = live.analyze(records, design)
    return dict(
        result,
        recruitment=counts,
        matching_patterns_to_review=duplicates if len(records) == live.TARGET else None,
        independent_review_required=True,
    )


def run(args):
    try:
        return _run(args)
    except BusyError:
        raise ValueError("the private roster is busy") from None
    except OSError:
        # Never display a local file name or session identifier in a CLI failure.
        raise ValueError(
            "cannot access the private roster or response, or destination already exists"
        ) from None
