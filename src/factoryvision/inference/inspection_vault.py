"""Windows-profile storage for enrolled inspection workspaces only."""

import hashlib
import json
import os
import secrets
import sqlite3
import stat
from contextlib import closing, contextmanager
from pathlib import Path
from threading import RLock

from factoryvision.inference import probe_accounts
from factoryvision.inference.probe_archive import _dpapi
from factoryvision.inference.probe_journal import checked_local_path

REQUIRE_LOGIN = "FACTORYVISION_INSPECTION_REQUIRE_LOGIN"
DIRECTORY = Path(".factoryvision") / "inspection-access"
FILE = DIRECTORY / "station.sqlite3"
MARKER = DIRECTORY.parent / "inspection-login.required"
_SCHEMA = (
    "CREATE TABLE sealed (kind TEXT, part INTEGER, data BLOB NOT NULL, "
    "PRIMARY KEY(kind,part)) STRICT"
)
_CHUNK = 512 * 1024
_LIMIT = 256  # 128 MiB per logical database
_LOCK = RLock()
_KNOWN = set()


class Denied(Exception):
    """Do not surface paths, account details or native errors."""


def check(ok):
    if not ok:
        raise Denied()


def _present(path):
    try:
        checked_local_path(path).lstat()
    except FileNotFoundError:
        return False
    return True


def protected(root):
    """An incomplete enrollment or local path failure must not reopen owner mode."""
    if REQUIRE_LOGIN in os.environ:
        return True
    try:
        path = checked_local_path(Path(root) / DIRECTORY)
        with _LOCK:
            if path in _KNOWN or _present(path) or _present(Path(root) / MARKER):
                _KNOWN.add(path)
                return True
            return False
    except (ValueError, OSError):
        return True


def _regular(path, limit):
    info = path.lstat()
    check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= limit)
    return info.st_size


def compare_copy(root, backup):
    """Admin console only. Compare a separate cold pair without opening it as SQLite."""
    directory = checked_local_path(backup)
    check(directory.is_dir())
    for relative, limit in ((MARKER, 32), (FILE, 600 * 1024 * 1024)):
        source = checked_local_path(Path(root) / relative)
        copy = checked_local_path(directory / relative)
        size = _regular(source, limit)
        check(_regular(copy, limit) == size and not source.samefile(copy))
        for suffix in ("-journal", "-wal", "-shm"):
            check(not _present(copy.with_name(copy.name + suffix)))
        before = copy.stat()
        with source.open("rb") as a, copy.open("rb") as b:
            check(
                hashlib.file_digest(a, "sha256").digest()
                == hashlib.file_digest(b, "sha256").digest()
            )
        after = copy.stat()
        check(
            os.path.samestat(before, after)
            and before.st_mtime_ns == after.st_mtime_ns
            and after.st_size == size
        )


def _prepare(root, path, marker):
    check(os.name == "nt" and not _present(marker))
    for name in ("visual-memory.sqlite3", "inspections.sqlite3", "manual-inspections.sqlite3"):
        for suffix in ("", "-journal", "-wal", "-shm"):
            check(not _present(root / DIRECTORY.parent / (name + suffix)))
    station = secrets.token_bytes(32)
    check(_dpapi(_dpapi(station, decrypt=False), decrypt=True) == station)
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=False)
    _KNOWN.add(path.parent)
    with marker.open("xb") as file:
        check(file.write(station) == len(station))
        file.flush()
        os.fsync(file.fileno())
    with path.open("xb"):
        pass


@contextmanager
def open_station(root, *, create=False, readonly=False):
    """One writer for grant checks, audit, retention and encrypted payload changes."""
    try:
        with _LOCK:
            path = checked_local_path(Path(root) / FILE)
            marker = checked_local_path(Path(root) / MARKER)
            check(not (readonly and create))
            if create:
                _prepare(Path(root), path, marker)
            check(_regular(marker, 32) == 32)
            with marker.open("rb") as file:
                station = file.read(33)
            check(len(station) == 32)
            prefix = (
                b"FV-inspections-v1"
                + station
                + hashlib.sha256(os.fsencode(os.path.normcase(path))).digest()
            )
            _regular(path, 600 * 1024 * 1024)
            for suffix in ("-journal", "-wal", "-shm"):
                check(not _present(path.with_name(path.name + suffix)))
            if not create:
                with path.open("rb") as file:
                    check(file.read(20)[18:] == b"\x01\x01")
            mode = "?mode=ro" if readonly else "?mode=rw"
            with closing(sqlite3.connect(path.as_uri() + mode, uri=True, timeout=1)) as db:
                db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 1024 * 1024)
                db.execute("PRAGMA trusted_schema=OFF")
                if readonly:
                    db.execute("PRAGMA query_only=ON")
                    db.execute("BEGIN")
                else:
                    db.execute("PRAGMA secure_delete=ON")
                    db.execute("BEGIN IMMEDIATE")
                if create:
                    db.execute(_SCHEMA)
                    original = b""
                    state = {"station": station.hex(), "accounts": {}, "events": [], "stores": {}}
                else:
                    check(
                        db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL").fetchmany(
                            2
                        )
                        == [(_SCHEMA,)]
                    )
                    row = db.execute(
                        "SELECT data FROM sealed WHERE kind='access' AND part=0"
                    ).fetchone()
                    check(row)
                    raw = _dpapi(row[0], decrypt=True)
                    check(raw.startswith(prefix))
                    original = raw[len(prefix) :]
                    state = json.loads(original)
                    check(state["station"] == station.hex())
                yield db, state
                data = json.dumps(state, separators=(",", ":")).encode("ascii")
                if data != original:
                    check(not readonly)
                    sealed = _dpapi(prefix + data, decrypt=False)
                    db.execute("INSERT OR REPLACE INTO sealed VALUES ('access',0,?)", (sealed,))
                db.commit()
    except (
        OSError,
        sqlite3.Error,
        ValueError,
        TypeError,
        KeyError,
        OverflowError,
        RecursionError,
        MemoryError,
        probe_accounts.Denied,
    ):
        raise Denied() from None


def _prefix(state, kind, generation):
    return (
        b"FV-data-v1"
        + bytes.fromhex(state["station"])
        + kind.encode("ascii")
        + bytes.fromhex(generation)
    )


def _read(db, state, kind):
    header = state["stores"].get(kind)
    count = db.execute("SELECT count(*) FROM sealed WHERE kind=?", (kind,)).fetchone()[0]
    if header is None:
        check(count == 0)
        return None
    generation, parts, digest = header
    check(0 < count == parts <= _LIMIT)
    prefix = _prefix(state, kind, generation)
    data = bytearray()
    for index, (sealed,) in enumerate(
        db.execute("SELECT data FROM sealed WHERE kind=? ORDER BY part", (kind,))
    ):
        raw = _dpapi(sealed, decrypt=True)
        tag = prefix + index.to_bytes(4)
        check(raw.startswith(tag) and 0 < len(raw) - len(tag) <= _CHUNK)
        data.extend(raw[len(tag) :])
    check(hashlib.sha256(data).hexdigest() == digest)
    return data


def _store(db, state, kind, data):
    check(0 < len(data) <= _LIMIT * _CHUNK)
    generation = secrets.token_hex(16)
    prefix = _prefix(state, kind, generation)
    db.execute("DELETE FROM sealed WHERE kind=?", (kind,))
    offsets = range(0, len(data), _CHUNK)
    for index, start in enumerate(offsets):
        tag = prefix + index.to_bytes(4)
        sealed = _dpapi(tag + data[start : start + _CHUNK], decrypt=False)
        db.execute("INSERT INTO sealed VALUES (?,?,?)", (kind, index, sealed))
    state["stores"][kind] = [generation, len(offsets), hashlib.sha256(data).hexdigest()]


class ManualRegions:
    """One sealed payload per crop. Only random storage handles are visible to SQLite."""

    _PREFIX = "manual-region-"

    def __init__(self, db, state):
        self._db = db
        self._state = state

    def _kind(self, token):
        check(type(token) is bytes and len(token) == 16)
        return self._PREFIX + token.hex()

    def verify_index(self, tokens):
        # Only read the outer primary key index. Check each crop's bytes on demand.
        expected = {self._kind(t) for t in tokens}
        check(len(expected) == len(tokens))
        headers = {k for k in self._state["stores"] if k.startswith(self._PREFIX)}
        check(expected == headers)
        rows = self._db.execute(
            "SELECT kind,part FROM sealed WHERE kind GLOB ?", (self._PREFIX + "*",)
        )
        check(set(rows.fetchmany(len(expected) + 1)) == {(kind, 0) for kind in expected})

    def save(self, data):
        token = secrets.token_bytes(16)
        kind = self._kind(token)
        check(kind not in self._state["stores"] and 0 < len(data) <= _CHUNK)
        _store(self._db, self._state, kind, data)
        return token

    def load(self, token):
        data = _read(self._db, self._state, self._kind(token))
        check(data is not None)
        return bytes(data)

    def discard(self, token):
        kind = self._kind(token)
        check(self._db.execute("DELETE FROM sealed WHERE kind=?", (kind,)).rowcount == 1)
        del self._state["stores"][kind]


class VisualRepairRegions(ManualRegions):
    """Keep new visual repair crops outside the bounded visual memory payload."""

    _PREFIX = "visual-repair-"


@contextmanager
def payload(db, state, kind, create):
    """Only ciphertext reaches the outer database and its rollback journal."""
    data = _read(db, state, kind)
    if data is None and not create:
        yield None, False
        return
    with closing(sqlite3.connect(":memory:")) as memory:
        if data is not None:
            memory.deserialize(data)
            del data
        memory.execute("PRAGMA temp_store=MEMORY")
        memory.execute("PRAGMA trusted_schema=OFF")
        memory.execute("PRAGMA max_page_count=32768")
        new = kind not in state["stores"]
        try:
            with memory:
                yield memory, new
        finally:
            # Visual expiry can commit even when the subsequent user action is stale.
            if memory.total_changes or new:
                _store(db, state, kind, memory.serialize())
