"""Offline disaster recovery for enrolled synthetic diagnostics on Windows."""

import ctypes
import hashlib
import json
import os
import re
import secrets
import sqlite3
import stat
import time
from contextlib import ExitStack, closing, contextmanager
from dataclasses import astuple, dataclass
from pathlib import Path

from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_activity as activity
from factoryvision.inference import probe_archive as archive
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_backup_cipher as cipher
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store
from factoryvision.inference.probe_backup_cipher import require
from factoryvision.inference.probe_journal import checked_local_path


@dataclass(frozen=True)
class Summary:
    fingerprint: str
    created: int
    requests: int
    actions: int
    archives: int
    audited: bool
    accounts: int


@dataclass(repr=False)
class _Image:
    summary: Summary
    users: list
    admin: str
    records: dict
    events: list
    source: bytes
    seed: bytes
    rows: list
    trace: activity._Trace
    has_journal: bool
    contents: bytes
    retained: int


def _bytes(encoded, size=32):
    require(type(encoded) is str and len(encoded) == size * 2)
    raw = bytes.fromhex(encoded)
    require(raw.hex() == encoded)
    return raw


def _int(value, minimum, maximum):
    require(type(value) is int and minimum <= value <= maximum)
    return value


def _dump(data):
    return json.dumps(data, allow_nan=False, separators=(",", ":")).encode("ascii")


def _logical_journal(journal, audited):
    """Check original ownership, event order and final slot contents in memory."""
    require(type(audited) is bool)
    if journal is None:
        return {}, [], b"", b""
    identity, binding, values, evidence = journal
    require(re.fullmatch("[0-9a-f]{32}", identity))
    require(len(binding) == 6 and binding[0] == "workbench-v2")
    _bytes(binding[1])
    for device, index in binding[2:]:
        _int(device, 0, 2**64 - 1)
        _int(index, 1, 2**128 - 1)
    require(type(values) is list and len(values) <= 64)
    records = {}
    for number, fields in enumerate(values, 1):
        row = store.Record(*fields)
        require(
            row.slot == number and row.state in store.TERMINAL and row.state not in store.UNCERTAIN
        )
        _int(row.charged, 0, 1)
        records[number] = row
    digest = store._digest(identity, binding, records)
    events = []
    raw = bytes.fromhex(evidence)
    require(bool(raw) == audited)
    if raw:
        _, digests, events = audit.decode_history(raw)
        store._verify_transitions(identity, binding, records, digests, events)
    return records, events, digest, raw


def _trace(data, users, snapshot, count):
    seed, head, segments, encoded = data
    seed = _bytes(seed)
    trace = activity._Trace(seed, [(alias,) for alias, _ in users])
    require(type(segments) is list and len(segments) <= archive.MAX_FILES)
    require(type(encoded) is list and len(encoded) <= activity._LIMIT * (len(segments) + 1))
    digest = seed
    rows = []
    for number, part in enumerate([*segments, None], 1):
        end = len(encoded)
        if number <= len(segments):
            end, stamp, admin = part
            _int(end, len(rows) + 1, len(encoded))
            _int(stamp, 1, 253402300799)
            require([admin, "administrator"] in users)
        require(end - len(rows) <= activity._LIMIT)
        for values in encoded[len(rows) : end]:
            n, stamp_row, actor, action, slot, pattern, result, events, covered, fingerprint = (
                values
            )
            require(all(type(v) is int for v in (n, stamp_row, slot, events, covered)))
            require(all(type(v) is str for v in (actor, action, pattern, result, fingerprint)))
            row = (
                n,
                stamp_row,
                _bytes(actor) if actor else b"",
                action,
                slot,
                pattern,
                result,
                events,
                covered,
                _bytes(fingerprint) if fingerprint else b"",
            )
            trace._accept(row)
            if pattern:
                require(slot <= count)
            rows.append(row)
            digest = activity._chain(digest, row)
        if number <= len(segments):
            trace.segments.append(activity.Segment(number, end, stamp, admin))
            trace.reviews = 0
    require(digest == _bytes(head))
    activity._validate(trace, snapshot, count)
    return seed, rows, trace


def _contents(data):
    """Portable diagnostic contents, excluding only the time of capture."""
    _, users, audited, journal, history = data
    # Without any activity a new random seed is generated on each capture.
    if not history[2] and not history[3]:
        history = None
    return hashlib.sha256(_dump([users, audited, journal, history])).digest()


def _decode(raw, key, expected, reference=None):
    require(hashlib.sha256(raw).digest() == _bytes(expected))
    payload = cipher.unseal(key, raw)
    data = json.loads(payload)
    require(payload == _dump(data))
    created, users, audited, journal, history = data
    _int(created, 1, 253402300799)
    require(type(users) is list and 1 <= len(users) <= ac.MAX_ACCOUNTS)
    require(
        all(
            ac.valid_alias(a) and r in ("operator", "supervisor", "administrator") for a, r in users
        )
    )
    require(len({a for a, _ in users}) == len(users))
    (admin,) = [a for a, r in users if r == "administrator"]
    records, events, digest, evidence = _logical_journal(journal, audited)
    prior = ()
    if reference is not None:
        require(evidence and reference.is_absolute())
        path = checked_local_path(reference / audit.FILENAME)
        audit._existing(path)
        with path.open("rb") as file:
            audit._fingerprint(path, file)
            retained = file.read(audit._LIMIT + 1)
        _, _, prior = audit.decode_history(retained)
        require(prior and evidence.startswith(retained))
    seed, rows, trace = _trace(history, users, digest, len(records))
    summary = Summary(
        expected,
        created,
        len(records),
        sum(e.action != "baseline" for e in trace.entries),
        len(trace.segments),
        audited,
        len(users),
    )
    return _Image(
        summary,
        users,
        admin,
        records,
        events,
        digest,
        seed,
        rows,
        trace,
        journal is not None,
        _contents(data),
        len(prior),
    )


@contextmanager
def _station():
    require(os.name == "nt" and audit.REFERENCE_ENVIRONMENT not in os.environ)
    require(not client.cleanup_uncertain() and client._CAPACITY.acquire(blocking=False))
    try:
        yield
    finally:
        client._CAPACITY.release()


def _checked_folder(path):
    require(path.is_absolute())
    folder = checked_local_path(path).resolve(strict=True)
    require(folder.is_dir() and ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) in (2, 3))
    return folder


def _separate(*paths):
    seen = []
    for folder in paths:
        require(not any(folder.is_relative_to(p) or p.is_relative_to(folder) for p in seen))
        seen.append(folder)


def _paths(root, path, reference=None):
    require(path.suffix.lower() == ".fvbk" and path.is_absolute())
    folder = _checked_folder(path.parent)
    require(root.is_absolute())
    _checked_folder(root.parent)
    station = checked_local_path(root).resolve()
    others = [_checked_folder(Path(os.environ[k])) for k in ("USERPROFILE", "LOCALAPPDATA")]
    separate = [folder, station]
    for name in (audit.ENVIRONMENT, archive.ENVIRONMENT):
        if name in os.environ:
            separate.append(_checked_folder(Path(os.environ[name])))
    if reference is not None:
        separate.append(_checked_folder(reference))
    _separate(*separate)
    for p in others:
        _separate(p, folder, *separate[2:])
    return checked_local_path(folder / path.name)


def _load(path, key, expected, reference=None):
    require(os.name == "nt" and path.is_absolute() and path.suffix.lower() == ".fvbk")
    info = checked_local_path(path).lstat()
    require(
        stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= cipher.MAX_FILE
    )
    with open(path, "rb", opener=archive._open_locked) as file:
        require(os.path.samestat(info, os.fstat(file.fileno())))
        raw = file.read(cipher.MAX_FILE + 1)
        require(len(raw) == info.st_size)
    return _decode(raw, key, expected, reference)


def verify(path, key, expected, *, reference=None):
    """Check an independently retained fingerprint before opening portable data."""
    return _load(path, key, expected, reference).summary


def _journal(root, stack):
    folder = os.environ.get(audit.ENVIRONMENT)
    directory = Path(folder) if folder else None
    journal = client._journal(root, None, create=False, audit_dir=directory)
    if journal is None:
        return None, b""
    path, identity, seals = journal
    require(isinstance(seals, store.WorkbenchSeals))
    # Keep a read transaction through the account snapshot. Reject abandoned
    # sidecars before SQLite can perform any recovery.
    path, witness = store._paths(path, new=False)
    require(not any(path.with_name(path.name + s).exists() for s in ("-journal", "-wal", "-shm")))
    require(path.stat().st_size <= 1024 * 1024)
    with path.open("rb") as file:
        require(file.read(20)[18:20] == b"\x01\x01")
    db = stack.enter_context(
        closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0))
    )
    db.execute("PRAGMA trusted_schema=OFF")
    db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
    db.execute("BEGIN")
    records = store._records(db, identity)
    with store._checkpoints(seals, readonly=True) as files:
        binding = store._binding(path, witness, files)
        digest = store._digest(identity, binding, records)
        head = digest
        raw = b""
        if directory is not None:
            raw, digests, events = audit.read_bound_history(directory, root)
            store._verify_transitions(identity, binding, records, digests, events)
            head = raw[-32:]
        with witness.open("rb") as guard:
            for file in (guard, *files):
                store._verify(file, head)
        store._observe(path, identity, binding, records, digest, remember=False)
    return [identity, binding, [astuple(records[n]) for n in sorted(records)], raw.hex()], digest


def _capture(root, session):
    require(session is not None)
    ac.require(root, session, "administrator")
    with ExitStack() as stack:
        journal, digest = _journal(root, stack)
        db = stack.enter_context(ac._database(root))
        activity._account(db, root, session, "administrator")
        users = db.execute("SELECT alias,role FROM accounts ORDER BY alias").fetchmany(
            ac.MAX_ACCOUNTS + 1
        )
        rows = []
        if activity._version(db):
            book = activity._Book(db, root, collect=rows)
            activity._validate(book, digest, len(journal[2]) if journal else 0)
            parts = [[s.through, s.stamp, s.account] for s in book.segments]
            seed, head = book.seed, book.head
        else:
            seed = head = secrets.token_bytes(32)
            parts = []
        history = [seed.hex(), head.hex(), parts, [activity._fields(row) for row in rows]]
        return _dump([int(time.time()), users, audit.ENVIRONMENT in os.environ, journal, history])


def create(root, session, path, key):
    """No database files, login verifiers, sessions or absolute paths are exported."""
    with _station():
        path = _paths(root, path)
        require(not path.exists())
        payload = _capture(root, session)
        raw = cipher.seal(key, payload)
        expected = hashlib.sha256(raw).hexdigest()
        preview = _decode(raw, key, expected)
        ac.require(root, session, "administrator")
        with path.open("xb", buffering=0) as file:
            require(file.write(raw) == len(raw))
            os.fsync(file.fileno())
        result = verify(path, key, expected)
        require(result == preview.summary)
        return result


def _rebuild_journal(root, image):
    directory = Path(os.environ[audit.ENVIRONMENT]) if image.summary.audited else None
    if directory is not None:
        audit.prepare(directory, root)
    if not image.has_journal:
        return b""
    journal = client._journal(root, None, create=True, audit_dir=directory)
    path, identity, seals = journal
    # Rebuild storage only. No listener, worker, dispatch or inference.
    with store.open_store(path, identity, checkpoint=seals) as ledger:
        if directory is not None:
            for event in image.events:
                row = image.records[event["slot"]]
                state = event["intended_state"]
                ledger.save(
                    row
                    if state == "succeeded"
                    else store.Record(
                        row.slot, row.condition, state, int(event["dispatch_possible"])
                    )
                )
        else:
            for row in image.records.values():
                ledger.save(store.Record(row.slot, row.condition))
                if row.charged:
                    ledger.save(store.Record(row.slot, row.condition, "dispatched", 1))
                ledger.save(row)
        require(ledger.records == image.records)
        return ledger.digest


def _restore_trace(root, db, image, current, held):
    activity._initialize(db)
    if image.trace.segments:
        db.execute(ac.ARCHIVE_SCHEMA)
        db.execute("PRAGMA user_version=2")
    # Earlier evidence stays historical. Only references to the original
    # current journal change to the freshly bound destination fingerprint.
    rows = [
        (*row[:-1], current) if image.source and row[-1] == image.source else row
        for row in image.rows
    ]
    digest = image.seed
    start = 0
    for segment in image.trace.segments:
        group = rows[start : segment.through]
        start = segment.through
        for row in group:
            digest = activity._chain(digest, row)
        receipt = (
            segment.number,
            start,
            digest,
            segment.stamp,
            activity._actor(image.seed, segment.account),
        )
        result = archive.write(
            held, archive.directory(root), image.seed, receipt, [activity._fields(r) for r in group]
        )
        db.execute("INSERT INTO activity_archives VALUES (?,?,?,?,?,?)", (*receipt, result))
    for row in rows[start:]:
        db.execute("INSERT INTO activity_v1 VALUES (?,?,?,?,?,?,?,?,?,?)", row)
        digest = activity._chain(digest, row)
    db.execute("UPDATE activity_head SET seed=?,total=?,head=?", (image.seed, len(rows), digest))
    return rows


def _readback(root, image, expected, rows, credentials):
    with ExitStack() as stack:
        journal, digest = _journal(root, stack)
        require(digest == expected and bool(journal) == image.has_journal)
        if journal:
            records, events, _, _ = _logical_journal(journal, image.summary.audited)
            require(records == image.records and events == image.events)
        with ac._database(root, pending=True) as db:
            roster = db.execute("SELECT alias,role,enabled FROM accounts ORDER BY alias").fetchall()
            require(roster == sorted((a, r, int(a == image.admin)) for a, r in image.users))
            require(
                db.execute(
                    "SELECT salt,verifier FROM accounts WHERE alias=?", (image.admin,)
                ).fetchone()
                == credentials
            )
            saved = []
            book = activity._Book(db, root, collect=saved)
            activity._validate(book, digest, len(image.records))
            require(
                saved == rows
                and book.entries == image.trace.entries
                and book.segments == image.trace.segments
            )


def _stage_restore(root, image, password):
    """Rebuild and verify, without publishing any sign-in marker."""
    require(not root.exists() and root.parent.is_dir())
    require(image.summary.audited == (audit.ENVIRONMENT in os.environ))
    require(not image.trace.segments or archive.ENVIRONMENT in os.environ)
    for setting in (audit.ENVIRONMENT, archive.ENVIRONMENT):
        if setting in os.environ:
            require(not any(_checked_folder(Path(os.environ[setting])).iterdir()))
    destination = root / client.DIRECTORY / "checks.sqlite3"
    store.require_unused_location(destination)
    require(not store.profile_seal(destination).parent.exists())
    credentials = ac._credentials(image.admin, password)
    recovery = (_bytes(image.summary.fingerprint), int(time.time()), len(image.records))
    root.mkdir(mode=0o700, exist_ok=False)
    with (
        ExitStack() as held,
        ac._database(root, write=True, create=True, recovery=recovery, pending=True) as db,
    ):
        for alias, role in image.users:
            enabled = int(alias == image.admin)
            salt, verifier = (
                credentials if enabled else (secrets.token_bytes(16), secrets.token_bytes(32))
            )
            db.execute(
                "INSERT INTO accounts VALUES (?,?,?,?,?,0,0)",
                (alias, role, salt, verifier, enabled),
            )
        digest = _rebuild_journal(root, image)
        rows = _restore_trace(root, db, image, digest, held)
    _readback(root, image, digest, rows, credentials)


def restore(root, path, key, expected, password, *, retired=False, reference=None):
    """Create a replacement, publishing the sign-in marker only after full readback."""
    require(retired is True)
    with _station():
        path = _paths(root, path, reference)
        require(not root.exists() and root.parent.is_dir())
        image = _load(path, key, expected, reference)
        _stage_restore(root, image, password)
        marker = checked_local_path(root / ac._MARKER)
        # Windows rename refuses an existing destination, including a racing one.
        checked_local_path(marker.with_suffix(".pending")).rename(marker)
        return image.summary
