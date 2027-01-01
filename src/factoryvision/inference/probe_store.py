"""Single-owner accounting for the synthetic API, separate from inspection history."""

import hashlib
import json
import math
import os
import re
import sqlite3
import stat
from contextlib import ExitStack, closing, contextmanager
from dataclasses import astuple, dataclass
from pathlib import Path
from threading import Lock
from uuid import uuid4

from factoryvision.inference import probe_audit
from factoryvision.inference.capture_probe import CONDITIONS
from factoryvision.inference.probe_journal import checked_local_path

ACTIVE = ("reserved", "dispatched", "cancelling")
UNCERTAIN = ("unknown", "interrupted")
TERMINAL = ("succeeded", "failed", "cancelled", "timed_out", *UNCERTAIN)
_HEADER = "CREATE TABLE owner_v1 (journal_id TEXT PRIMARY KEY) STRICT"
_TABLE = """CREATE TABLE requests (
    slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 64),
    condition TEXT NOT NULL, state TEXT NOT NULL, charged INTEGER NOT NULL,
    luma REAL, contrast REAL
) STRICT"""


class Unavailable(RuntimeError):
    def __init__(self):
        super().__init__("Check the original probe store and its companion file.")


class SidecarPresent(Unavailable):
    """Preserve possible recovery data. Read-only verification cannot process it."""


def _require(ok):
    if not ok:
        raise Unavailable()


@dataclass(frozen=True)
class Record:
    slot: int
    condition: str
    state: str = "reserved"
    charged: int = 0
    luma: float | None = None
    contrast: float | None = None

    def __post_init__(self):
        _require(type(self.slot) is int and 1 <= self.slot <= 64)
        _require(self.condition in CONDITIONS and self.state in ACTIVE + TERMINAL)
        _require(self.charged in (0, 1))
        if self.state == "reserved":
            _require(not self.charged)
        if self.state in ("dispatched", "succeeded"):
            _require(self.charged)
        for value in (self.luma, self.contrast):
            if self.state == "succeeded":
                _require(type(value) is float and math.isfinite(value) and 0 <= value <= 255)
            else:
                _require(value is None)

    def public(self):
        data = {
            "slot": self.slot,
            "condition": self.condition,
            "state": self.state,
            "dispatch_possible": bool(self.charged),
        }
        if self.state == "succeeded":
            data.update(luma_mean=self.luma, edge_contrast_rms=self.contrast)
        return data


def _paths(path, *, new, checkpoint=None):
    path = checked_local_path(Path(path))
    _require(path.suffix.lower() == ".sqlite3")
    if not isinstance(checkpoint, RehearsalSeal):
        with _lock:
            _require(_location(path) not in _disposable)
    guard = path.with_name(path.name + "-guard")
    for suffix in ("", "-guard", "-journal", "-wal", "-shm"):
        candidate = checked_local_path(path.with_name(path.name + suffix))
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            _require(new or suffix not in ("", "-guard"))
            continue
        _require(not new and stat.S_ISREG(info.st_mode) and info.st_nlink == 1)
    return path, guard


@contextmanager
def _exclusive(path):
    # Keep one SQLite owner across transactions, including while a worker is alive.
    with closing(
        sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=0, check_same_thread=False)
    ) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        _require(db.execute("PRAGMA locking_mode=EXCLUSIVE").fetchone() == ("exclusive",))
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN EXCLUSIVE")
        yield db


@dataclass(frozen=True)
class RehearsalSeal:
    """6A.20 journals have a separate digest domain, even after a directory rename."""

    path: Path


@dataclass(frozen=True)
class WorkbenchSeals:
    workspace: Path
    profile: Path
    audit_dir: Path | None = None


def _audit(path, checkpoint, *, new=False):
    directory = checkpoint.audit_dir if isinstance(checkpoint, WorkbenchSeals) else None
    return probe_audit.writer(
        directory, path.parents[2] if directory is not None else None, new=new
    )


@contextmanager
def _checkpoints(checkpoint, *, new=False, readonly=False):
    """Keep earlier bindings distinct. Never create missing files on reopen."""
    paths = () if checkpoint is None else (checkpoint,)
    if isinstance(checkpoint, RehearsalSeal):
        paths = (checkpoint.path,)
    if isinstance(checkpoint, WorkbenchSeals):
        paths = (checkpoint.workspace, checkpoint.profile)
    with ExitStack() as stack:
        seals = []
        for path in paths:
            path = checked_local_path(Path(path))
            if new:
                file = path.open("xb", buffering=0)
            else:
                info = path.lstat()
                _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == 32)
                file = path.open("rb" if readonly else "r+b", buffering=0)
            seals.append(stack.enter_context(file))
        yield tuple(seals)


def _binding(path, witness, seals):
    """A copied set must not silently become another authority for the same slots."""
    files = (path.stat(), witness.stat(), *(os.fstat(file.fileno()) for file in seals))
    _require(all(info.st_ino and info.st_nlink == 1 for info in files))
    ids = tuple((info.st_dev, info.st_ino) for info in files)
    if len(seals) == 2:
        return ("workbench-v2", _location(path).hex(), *ids)
    return ids


def _journal_binding(path, witness, seals, checkpoint):
    files = _binding(path, witness, seals)
    if isinstance(checkpoint, RehearsalSeal):
        return ("inference-rehearsal-v1", _location(path).hex(), *files)
    return files


def _digest(identity, binding, records):
    payload = [identity, binding, [astuple(records[key]) for key in sorted(records)]]
    return hashlib.sha256(json.dumps(payload, allow_nan=False).encode("ascii")).digest()


def _seal(guard, digest):
    # Flush before SQLite commits. Mismatches after interruption block admission.
    guard.seek(0)
    _require(guard.write(digest) == len(digest))
    guard.flush()
    os.fsync(guard.fileno())


def _verify(file, expected):
    file.seek(0)
    _require(file.read(33) == expected)


# A shared Demo process outlives individual tabs. Never evict earlier evidence
# to admit a different workspace. This is not a durable recovery authority.
_MAX_LOCATIONS = 128
_observed: dict[bytes, tuple[int, bytes]] = {}
# One additional, process-wide reservation for a runner-owned temporary journal.
# A pending reservation has no digest until the first sealed commit.
_disposable: dict[bytes, tuple[int, bytes] | None] = {}
_lock = Lock()


def _location(path):
    return hashlib.sha256(os.fsencode(os.path.normcase(path))).digest()


def _history(key):
    """Resolve under _lock, including writes from the supervisor thread."""
    return _disposable if key in _disposable else _observed


def _admissible(key):
    if key in _disposable:
        return _disposable[key] is None
    return key not in _observed and len(_observed) < _MAX_LOCATIONS


def profile_seal(path):
    """A fixed-size receipt outside both workspace trees, scoped to this launch root."""
    path = checked_local_path(Path(path))
    profile = Path(os.environ.get("LOCALAPPDATA", ""))
    _require(profile.is_absolute())
    profile = checked_local_path(profile)
    _require(profile.is_dir())
    folder = profile / "FactoryVision" / "ProbeContinuity" / "v1" / _location(path).hex()
    _require(not folder.is_relative_to(path.parents[2]))
    return checked_local_path(folder / "checks.sqlite3-anchor")


def require_unused_location(path):
    """Check before provisioning either folder, including from a fresh session."""
    key = _location(checked_local_path(Path(path)))
    with _lock:
        _require(key not in _disposable and _admissible(key))


def _observe(path, identity, binding, records, digest, *, remember=True):
    """Verify the previous prefix under the SQLite owner lock, before recovery."""
    key = _location(path)
    with _lock:
        history = _history(key)
        prior = history.get(key)
        if prior is None:
            _require(not remember or _admissible(key))
        else:
            count, expected = prior
            _require(len(records) >= count)
            prefix = {slot: records[slot] for slot in sorted(records)[:count]}
            _require(_digest(identity, binding, prefix) == expected)
        if remember:
            history[key] = len(records), digest
    return key


def initialize(path, *, checkpoint=None):
    """Provision a new journal. A missing file is never recreated on reopen."""
    path, witness = _paths(path, new=True, checkpoint=checkpoint)
    if checkpoint is not None:
        with _lock:
            _require(_admissible(_location(path)))
    identity = uuid4().hex
    with path.open("xb"):
        pass
    with (
        _audit(path, checkpoint, new=True) as audit,
        witness.open("xb") as guard,
        _checkpoints(checkpoint, new=True) as seals,
        _exclusive(path) as db,
    ):
        db.execute(_HEADER)
        db.execute(_TABLE)
        db.execute("INSERT INTO owner_v1 VALUES (?)", (identity,))
        binding = _journal_binding(path, witness, seals, checkpoint)
        digest = _digest(identity, binding, {})
        head = audit.append(digest) if audit else digest
        for file in reversed(seals):
            _seal(file, head)
        _seal(guard, head)
        db.commit()
        if seals:
            _observe(path, identity, binding, {}, digest)
    return identity


def _records(db, identity):
    _require(
        db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL ORDER BY name").fetchmany(3)
        == [(_HEADER,), (_TABLE,)]
    )
    _require(db.execute("SELECT journal_id FROM owner_v1").fetchmany(2) == [(identity,)])
    rows = db.execute("SELECT * FROM requests").fetchmany(65)
    records = {row[0]: Record(*row) for row in rows}
    _require(len(rows) == len(records) <= 64)
    return records


class _Store:
    """Used only under the service lock. A write failure poisons this session."""

    def __init__(self, db, guard, identity, binding, seals, audit=None):
        self.audit = audit
        self.seals = seals
        self.location = None
        self.db, self.guard, self.identity, self.binding = db, guard, identity, binding
        self.available = True
        self.records = _records(db, identity)
        self.digest = _digest(identity, binding, self.records)
        self.head = audit.verify(self.digest) if audit else self.digest
        _verify(guard, self.head)
        for file in seals:
            _verify(file, self.head)
        db.commit()

    def save(self, record):
        _require(self.available)
        old = self.records.get(record.slot)
        if old is None:
            _require(record.state == "reserved")
        else:
            _require(old.condition == record.condition and old.state in ACTIVE)
            if record.state == "dispatched":
                _require(old.state == "reserved")
            else:
                _require(record.charged == old.charged)
                _require(record.state in TERMINAL or record.state == "cancelling")
                if old.state == "cancelling":
                    _require(record.state in ("cancelled", *UNCERTAIN))
        records = {**self.records, record.slot: record}
        self.available = False
        digest = _digest(self.identity, self.binding, records)
        _verify(self.guard, self.head)
        for file in self.seals:
            _verify(file, self.head)
        with self.db:
            self.db.execute("BEGIN EXCLUSIVE")
            self.db.execute("INSERT OR REPLACE INTO requests VALUES (?,?,?,?,?,?)", astuple(record))
            # A partial external append or local write must block the next open.
            head = self.audit.append(digest, record) if self.audit else digest
            for file in reversed(self.seals):
                _seal(file, head)
            _seal(self.guard, head)
        self.head = head
        self.digest = digest
        self.records = records
        # The commit can succeed even when the response never reaches the client.
        # The exclusive owner holds this location through all state transitions.
        if self.location is not None:
            with _lock:
                _history(self.location)[self.location] = len(records), digest
        self.available = True


def _verify_transitions(identity, binding, records, digests, events):
    # Every state except a successful measurement can be reconstructed solely
    # from the intent. Successful slots are terminal, so use their stored scalars.
    progress = {}
    _require(_digest(identity, binding, progress) == digests[0])
    for event, expected in zip(events, digests[1:], strict=True):
        slot = event["slot"]
        state = event["intended_state"]
        stored = records.get(slot)
        _require(stored is not None and stored.condition == event["condition"])
        if state == "succeeded":
            _require(stored.state == state)
            progress[slot] = stored
        else:
            progress[slot] = Record(slot, stored.condition, state, int(event["dispatch_possible"]))
        _require(_digest(identity, binding, progress) == expected)
    _require(progress == records)


def verify_history(path, identity, checkpoint, *, reference_dir=None, observe=None):
    """Compare the original audited files without recovery, registration or write access."""
    _require(isinstance(checkpoint, WorkbenchSeals) and checkpoint.audit_dir is not None)
    path, witness = _paths(path, new=False)
    for suffix in ("-journal", "-wal", "-shm"):
        if path.with_name(path.name + suffix).exists():
            raise SidecarPresent()
    # A read-only WAL connection could still create shared-memory sidecars.
    # Only the small, original rollback-mode database is eligible for review.
    _require(path.stat().st_size <= 1024 * 1024)
    with path.open("rb") as file:
        header = file.read(20)
        _require(header[:16] == b"SQLite format 3\x00" and header[18:20] == b"\x01\x01")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        db.execute("PRAGMA temp_store=MEMORY")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        db.execute("BEGIN")
        # The first SELECT takes a shared lock. Hold it while checking every file.
        records = _records(db, identity)
        with witness.open("rb") as guard, _checkpoints(checkpoint, readonly=True) as seals:
            binding = _binding(path, witness, seals)
            raw, digests, events = probe_audit.read_bound_history(
                checkpoint.audit_dir, path.parents[2]
            )
            for file in (guard, *seals):
                _verify(file, raw[-32:])
            _verify_transitions(identity, binding, records, digests, events)
            _observe(path, identity, binding, records, digests[-1], remember=False)
            reference_count = None
            if reference_dir is not None:
                reference_count = probe_audit.compare_reference(
                    reference_dir, checkpoint.audit_dir, path.parents[2], raw
                )
            if observe is not None:
                observe(digests[-1])
    return len(records), events, reference_count


def earlier_records(path, identity, *, checkpoint=None, observe=None, remember=True):
    """Read an intact legacy log without permission to recover, enroll or change it."""
    path, witness = _paths(path, new=False)
    for suffix in ("-journal", "-wal", "-shm"):
        _require(not path.with_name(path.name + suffix).exists())
    with (
        closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=0)) as db,
        witness.open("rb") as guard,
        _checkpoints(checkpoint, readonly=True) as seals,
    ):
        db.execute("PRAGMA trusted_schema=OFF")
        db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
        db.execute("BEGIN")
        log = _Store(db, guard, identity, _binding(path, witness, seals), seals)
        _observe(path, identity, log.binding, log.records, log.digest, remember=remember)
        if observe is not None:
            observe(log.digest)
        return tuple(log.records[key] for key in sorted(log.records))


@contextmanager
def open_store(path, identity, *, checkpoint=None):
    _require(type(identity) is str and re.fullmatch("[a-f0-9]{32}", identity))
    path, witness = _paths(path, new=False, checkpoint=checkpoint)
    with (
        _exclusive(path) as db,
        witness.open("r+b", buffering=0) as guard,
        _checkpoints(checkpoint) as seals,
        _audit(path, checkpoint) as audit,
    ):
        store = _Store(
            db, guard, identity, _journal_binding(path, witness, seals, checkpoint), seals, audit
        )
        if seals:
            store.location = _observe(path, identity, store.binding, store.records, store.digest)
        try:
            yield store
        finally:
            store.available = False
