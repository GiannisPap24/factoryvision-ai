"""Named local accounts for synthetic diagnostics. No Windows credentials or web tokens."""

import hashlib
import os
import re
import secrets
import sqlite3
import stat
import struct
import time
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import BoundedSemaphore, Lock
from weakref import WeakKeyDictionary

from factoryvision.inference.probe_journal import checked_local_path

_RESTORED = struct.Struct(">4s32sQH")
REQUIRE_LOGIN = "FACTORYVISION_PROBE_REQUIRE_LOGIN"
DIRECTORY = Path(".factoryvision") / "probe-access"
_MARKER = DIRECTORY.parent / "probe-login.required"
LIFETIME = 15 * 60
MAX_ACCOUNTS = 64
_ROLES = ("operator", "supervisor", "administrator")
_SCHEMA = (
    "CREATE TABLE accounts (alias TEXT PRIMARY KEY, role TEXT NOT NULL, "
    "salt BLOB NOT NULL, verifier BLOB NOT NULL, enabled INTEGER NOT NULL, "
    "failures INTEGER NOT NULL, retry_after INTEGER NOT NULL) STRICT"
)
# Version zero is the unchanged phase 15 store. First authenticated activity
# creates both private tables and changes the version in the same transaction.
ACTIVITY_SCHEMA = (
    "CREATE TABLE activity_head (seed BLOB NOT NULL, total INTEGER NOT NULL, "
    "head BLOB NOT NULL) STRICT",
    "CREATE TABLE activity_v1 (seq INTEGER PRIMARY KEY, stamp INTEGER NOT NULL, "
    "actor BLOB NOT NULL, action TEXT NOT NULL, slot INTEGER NOT NULL, "
    "pattern TEXT NOT NULL, outcome TEXT NOT NULL, events INTEGER NOT NULL, "
    "covered INTEGER NOT NULL, snapshot BLOB NOT NULL) STRICT",
)
ARCHIVE_SCHEMA = (
    "CREATE TABLE activity_archives (number INTEGER PRIMARY KEY, through INTEGER NOT NULL, "
    "head BLOB NOT NULL, stamp INTEGER NOT NULL, actor BLOB NOT NULL, "
    "file_hash BLOB NOT NULL) STRICT"
)
_KDF = BoundedSemaphore(1)
_LOCK = Lock()
# Serialize local transactions so another tab never mistakes our own short-lived
# rollback journal for abandoned recovery data.
_DB_LOCK = Lock()
_PROTECTED = set()
_SESSIONS = WeakKeyDictionary()


class Denied(Exception):
    """Fixed operator-facing failure. Do not propagate native errors."""


class Session:
    """An opaque, server-only object. Its identity must be in the local registry."""


@dataclass(frozen=True, repr=False)
class _Grant:
    path: Path
    alias: str
    role: str
    salt: bytes
    deadline: float


def _require(allowed):
    if not allowed:
        raise Denied()


@contextmanager
def _safe():
    try:
        yield
    except (OSError, sqlite3.Error, ValueError, OverflowError, TypeError):
        raise Denied() from None


def protected(root):
    """Remember enrollment in this process even after the whole directory is lost."""
    if REQUIRE_LOGIN in os.environ:
        return True
    try:
        folder = checked_local_path(Path(root) / DIRECTORY)
        with _LOCK:
            if folder in _PROTECTED:
                return True
            try:
                folder.lstat()
            except FileNotFoundError:
                try:
                    checked_local_path(Path(root) / _MARKER).lstat()
                except FileNotFoundError:
                    try:
                        checked_local_path(Path(root) / _MARKER.with_suffix(".pending")).lstat()
                    except FileNotFoundError:
                        return False
            _PROTECTED.add(folder)
            return True
    except (OSError, ValueError):
        return True


def _path(root):
    return checked_local_path(Path(root) / DIRECTORY / "accounts.sqlite3")


def _decode_restore(raw):
    magic, fingerprint, stamp, count = _RESTORED.unpack(raw)
    _require(magic == b"FVR1" and 0 < stamp < 253402300800 and count <= 64)
    return fingerprint.hex(), stamp, count


def recovery_info(root, session):
    """Show the last cutover only to a signed-in diagnostics account."""
    with _database(root) as db:
        _grant(db, root, session)
        with checked_local_path(Path(root) / _MARKER).open("rb") as file:
            raw = file.read(33 + _RESTORED.size)
        return None if len(raw) == 32 else _decode_restore(raw[32:])


@contextmanager
def _database(root, *, write=False, create=False, recovery=None, pending=False):
    with _safe(), _DB_LOCK:
        path = _path(root)
        marker = checked_local_path(Path(root) / _MARKER)
        incomplete = checked_local_path(marker.with_suffix(".pending"))
        if pending:
            _require(not marker.exists())
            marker = incomplete
        else:
            _require(not incomplete.exists())
        _require(recovery is None or (pending and create))
        if create:
            _require(not marker.exists())
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=False)
            with path.open("xb"):
                pass
        info = path.lstat()
        _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= 1024 * 1024)
        _require(info.st_ino)
        binding = hashlib.sha256(
            os.fsencode(os.path.normcase(path)) + f"/{info.st_dev}/{info.st_ino}".encode("ascii")
        ).digest()
        if create:
            suffix = b""
            if recovery:
                suffix = _RESTORED.pack(b"FVR1", *recovery)
                _decode_restore(suffix)
                binding = hashlib.sha256(binding + suffix).digest()
            with marker.open("xb") as file:
                _require(file.write(binding + suffix) == len(binding + suffix))
                file.flush()
                os.fsync(file.fileno())
        else:
            stamp = marker.lstat()
            _require(stat.S_ISREG(stamp.st_mode) and stamp.st_nlink == 1)
            _require(stamp.st_size in (32, 32 + _RESTORED.size))
            with marker.open("rb") as file:
                raw = file.read(stamp.st_size + 1)
            _require(len(raw) == stamp.st_size)
            if len(raw) > 32:
                _decode_restore(raw[32:])
                binding = hashlib.sha256(binding + raw[32:]).digest()
            _require(raw[:32] == binding)
        for suffix in ("-journal", "-wal", "-shm"):
            _require(not checked_local_path(path.with_name(path.name + suffix)).exists())
        if not create:
            with path.open("rb") as source:
                _require(source.read(20)[18:20] == b"\x01\x01")
        mode = "rw" if write else "ro"
        with closing(sqlite3.connect(path.as_uri() + "?mode=" + mode, uri=True, timeout=1)) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 65536)
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if create:
                db.execute(_SCHEMA)
            version = db.execute("PRAGMA user_version").fetchone()[0]
            _require(version in (0, 1, 2))
            schema = (_SCHEMA, *ACTIVITY_SCHEMA) if version else (_SCHEMA,)
            if version == 2:
                schema = (*schema, ARCHIVE_SCHEMA)
            entries = db.execute("SELECT sql FROM sqlite_schema WHERE sql IS NOT NULL").fetchmany(5)
            _require(sorted(entries) == sorted((sql,) for sql in schema))
            yield db
            if write:
                db.commit()


def valid_alias(alias):
    return type(alias) is str and bool(re.fullmatch(r"[a-z][a-z0-9-]{2,31}", alias))


def valid_password(password):
    return type(password) is str and 15 <= len(password) <= 128 and bool(password.strip())


def _derive(password, salt):
    _require(_KDF.acquire(blocking=False))
    try:
        return hashlib.scrypt(
            password.encode("utf-8"),
            salt=salt,
            n=2**15,
            r=8,
            p=3,
            dklen=32,
            maxmem=48 * 1024 * 1024,
        )
    finally:
        _KDF.release()


def _credentials(alias, password):
    _require(valid_alias(alias) and valid_password(password))
    salt = secrets.token_bytes(16)
    return salt, _derive(password, salt)


def initialize(root, alias, password):
    """Trusted local console only. Exclusive creation, with no reset or adoption."""
    with _safe():
        salt, verifier = _credentials(alias, password)
        with _database(root, write=True, create=True) as db:
            db.execute(
                "INSERT INTO accounts VALUES (?, 'administrator', ?, ?, 1, 0, 0)",
                (alias, salt, verifier),
            )
        _require(protected(root))


def login(root, alias, password):
    """Admit one named account. Throttle failures in the private account store."""
    _require(valid_alias(alias) and type(password) is str and 0 < len(password) <= 128)
    with _database(root, write=True) as db:
        row = db.execute(
            "SELECT role,salt,verifier,enabled,failures,retry_after FROM accounts WHERE alias=?",
            (alias,),
        ).fetchone()
        now = int(time.time())
        if row:
            role, salt, verifier, enabled, failures, retry_after = row
            _require(retry_after <= now and len(salt) == 16 and len(verifier) == 32)
        else:
            salt, verifier = secrets.token_bytes(16), secrets.token_bytes(32)
        match = secrets.compare_digest(_derive(password, salt), verifier)
        accepted = bool(row and match and enabled == 1 and role in _ROLES)
        if row and (not accepted or failures or retry_after):
            attempts = 0 if accepted else failures + 1
            until = now + 60 if attempts >= 5 else 0
            db.execute(
                "UPDATE accounts SET failures=?,retry_after=? WHERE alias=?",
                (0 if until else attempts, until, alias),
            )
    _require(accepted)
    session = Session()
    with _safe(), _LOCK:
        _SESSIONS[session] = _Grant(_path(root), alias, role, salt, time.monotonic() + LIFETIME)
    return session


def logout(session):
    if type(session) is Session:
        with _LOCK:
            _SESSIONS.pop(session, None)


def _grant(db, root, session):
    _require(type(session) is Session)
    with _LOCK:
        grant = _SESSIONS.get(session)
    _require(grant is not None and grant.path == _path(root) and time.monotonic() < grant.deadline)
    row = db.execute(
        "SELECT role,salt,enabled FROM accounts WHERE alias=?", (grant.alias,)
    ).fetchone()
    _require(row == (grant.role, grant.salt, 1))
    return grant


def identity(root, session):
    with _database(root) as db:
        grant = _grant(db, root, session)
        return grant.alias, grant.role


def require(root, session, role):
    """Compatibility is limited to unenrolled, owner-only workspaces."""
    if session is None and not protected(root):
        return
    _require(identity(root, session)[1] == role)


def roster(root, session):
    with _database(root) as db:
        _require(_grant(db, root, session).role == "administrator")
        rows = db.execute("SELECT alias,role,enabled FROM accounts ORDER BY alias").fetchmany(
            MAX_ACCOUNTS + 1
        )
        _require(
            len(rows) <= MAX_ACCOUNTS
            and all(valid_alias(a) and r in _ROLES and e in (0, 1) for a, r, e in rows)
        )
        return rows


def provision(root, session, alias, role, password, *, replace=False):
    """Only the bootstrap administrator manages the two non-admin roles."""
    _require(role in ("operator", "supervisor") and type(replace) is bool)
    with _database(root, write=True) as db:
        _require(_grant(db, root, session).role == "administrator")
        salt, verifier = _credentials(alias, password)
        if replace:
            cur = db.execute(
                "UPDATE accounts SET role=?,salt=?,verifier=?,enabled=1,failures=0,"
                "retry_after=0 WHERE alias=? AND role!='administrator'",
                (role, salt, verifier, alias),
            )
            _require(cur.rowcount == 1)
        else:
            _require(db.execute("SELECT count(*) FROM accounts").fetchone()[0] < MAX_ACCOUNTS)
            db.execute("INSERT INTO accounts VALUES (?,?,?,?,1,0,0)", (alias, role, salt, verifier))


def disable(root, session, alias):
    with _database(root, write=True) as db:
        _require(_grant(db, root, session).role == "administrator" and valid_alias(alias))
        cur = db.execute(
            "UPDATE accounts SET enabled=0 WHERE alias=? AND role!='administrator' AND enabled=1",
            (alias,),
        )
        _require(cur.rowcount == 1)


def change_password(root, session, password):
    with _database(root, write=True) as db:
        grant = _grant(db, root, session)
        salt, verifier = _credentials(grant.alias, password)
        db.execute(
            "UPDATE accounts SET salt=?,verifier=?,failures=0,retry_after=0 WHERE alias=?",
            (salt, verifier, grant.alias),
        )
