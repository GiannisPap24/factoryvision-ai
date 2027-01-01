"""Portable inspection snapshots and isolated Windows recovery, distinct from 6A."""

import base64
import hashlib
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from pathlib import Path

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_snapshot as snapshot
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import probe_backup_cipher as cipher
from factoryvision.inference.inspection_vault import check
from factoryvision.inference.probe_journal import checked_local_path
from factoryvision.inference.visual_store import PHOTO

_MAGIC = b"FVINS001"
_BLOCK = 2 * 1024 * 1024
_LIMIT = 1024 * 1024 * 1024


class Unavailable(Exception):
    """Fixed outward failure for native errors, private content and all invalid inputs."""


@dataclass(frozen=True)
class Summary:
    fingerprint: str
    created: int
    inventory: snapshot.Inventory
    identities: int
    events: int
    restored: bool = False


@dataclass(repr=False)
class _Verified:
    summary: Summary
    meta: list = field(repr=False)
    digest: str


@contextmanager
def _guard():
    try:
        check(os.name == "nt")
        yield
    except (
        vault.Denied,
        cipher.InvalidBackup,
        sqlite3.Error,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        AttributeError,
        ArithmeticError,
        MemoryError,
        RuntimeError,
        StopIteration,
    ):
        raise Unavailable() from None


def _now():
    return time.time_ns() // 1000


def _fresh(summary):
    check(summary.created <= _now() < summary.inventory.deadline)


def _outside_station(folder):
    for parent in (folder, *folder.parents):
        check(parent.name.casefold() != ".factoryvision")
        check(not vault._present(parent / vault.MARKER.parent))


def _file(path):
    check(isinstance(path, Path) and path.is_absolute() and path.suffix.lower() == ".fvi5")
    check(".." not in path.parts)
    checked = checked_local_path(path)
    folder = checked.parent.resolve(strict=True)
    check(folder.is_dir())
    _outside_station(folder)
    return folder / checked.name


def _separate(a, b):
    check(not a.is_relative_to(b) and not b.is_relative_to(a))


def _encode_blob(value):
    check(type(value) is bytes)
    return {"rgb_or_binary": base64.b64encode(value).decode("ascii")}


def _decode_blob(value):
    check(set(value) == {"rgb_or_binary"})
    return base64.b64decode(value["rgb_or_binary"], validate=True)


def _line(value):
    raw = (
        json.dumps(value, default=_encode_blob, separators=(",", ":"), allow_nan=False).encode(
            "ascii"
        )
        + b"\n"
    )
    check(len(raw) <= _BLOCK)
    return raw


def _write(file, key, meta, records, deadline):
    """A distinct format inside each authenticated block binds its index and snapshot."""
    identity = secrets.token_bytes(16)
    digest = hashlib.sha256()
    output = hashlib.sha256()

    def emit(raw):
        check(meta[0] <= _now() < deadline)
        check(file.tell() + len(raw) <= _LIMIT and file.write(raw) == len(raw))
        output.update(raw)

    def block(index, data):
        payload = _MAGIC + identity + index.to_bytes(4) + data
        sealed = cipher.seal(key, payload)
        emit(len(sealed).to_bytes(4) + sealed)

    emit(_MAGIC + identity)
    buffer = bytearray(_line(meta))
    index = 0
    digest.update(buffer)
    for record in records:
        raw = _line(record)
        digest.update(raw)
        if len(buffer) + len(raw) > _BLOCK:
            block(index, buffer)
            buffer.clear()
            index += 1
        buffer.extend(raw)
    block(index, buffer)
    block(index + 1, _line(["end", digest.hexdigest()]))
    file.flush()
    os.fsync(file.fileno())
    return output.hexdigest()


def _read(file, key, expected):
    check(type(expected) is str and re.fullmatch("[0-9a-f]{64}", expected))
    check(secrets.compare_digest(hashlib.file_digest(file, "sha256").hexdigest(), expected))
    file.seek(0)
    prefix = file.read(len(_MAGIC) + 16)
    check(prefix.startswith(_MAGIC) and len(prefix) == len(_MAGIC) + 16)
    wire = hashlib.sha256(prefix)
    index = 0
    while field_size := file.read(4):
        size = int.from_bytes(field_size)
        check(len(field_size) == 4 and 0 < size <= cipher.MAX_FILE and file.tell() + size <= _LIMIT)
        sealed = file.read(size)
        check(len(sealed) == size)
        wire.update(field_size)
        wire.update(sealed)
        block = cipher.unseal(key, sealed)
        tag = prefix + index.to_bytes(4)
        check(block.startswith(tag) and block.endswith(b"\n") and len(block) <= _BLOCK + len(tag))
        data = block[len(tag) :]
        check(0 < data.count(b"\n") <= 65536)
        for raw in data.splitlines(keepends=True):
            value = json.loads(raw.decode("ascii"), object_hook=_decode_blob)
            check(type(value) is list and _line(value) == raw)
            yield value
        index += 1
    check(index >= 2 and secrets.compare_digest(wire.hexdigest(), expected))


def _readback_digest(meta, records):
    digest = hashlib.sha256(_line(meta))
    for record in records:
        digest.update(_line(record))
    return digest.hexdigest()


def _load(path, key, expected, destination=None):
    before = path.lstat()
    size = vault._regular(path, _LIMIT)
    check(size > 0)
    with path.open("rb") as file:
        check(os.path.samestat(before, os.fstat(file.fileno())))
        records = _read(file, key, expected)
        meta = next(records)
        roles = snapshot.validate_metadata(meta)
        created = meta[0]
        inventory = snapshot.Inventory(created + PHOTO)
        summary = Summary(expected, created, inventory, len(roles), len(meta[4]))
        _fresh(summary)
        # Compare the digest of the *rebuilt* rows with the source stream.
        digest = _readback_digest(meta, snapshot.rebuild(records, meta, inventory, destination))
        check(next(records) == ["end", digest] and next(records, None) is None)
    after = path.lstat()
    check(
        os.path.samestat(before, after)
        and before.st_mtime_ns == after.st_mtime_ns
        and size == after.st_size
    )
    _fresh(summary)
    return _Verified(summary, meta, digest)


def verify(path, key, expected):
    """Verify against the fingerprint held independently by the custodian."""
    with _guard():
        return _load(_file(path), key, expected).summary


def _authorize(root, state, admin, supervisor):
    owner = access._regular_grant(root, state, admin)
    exporter = access._regular_grant(root, state, supervisor)
    check(owner.role == "administrator" and exporter.role == "supervisor")
    check(not owner.blind and not exporter.blind and owner.alias != exporter.alias)
    return exporter.alias


def create(root, admin, supervisor, path, key):
    """Hold one read transaction through publication. Never expire or mutate source data."""
    with _guard():
        check(isinstance(root, Path) and root.is_absolute())
        source = checked_local_path(root).resolve(strict=True)
        path = _file(path)
        _separate(source, path.parent)
        check(not vault._present(path))
        partial = path.with_name(secrets.token_hex(16) + ".fvi5.partial")
        with vault.open_station(root, readonly=True) as (db, state):
            alias = _authorize(root, state, admin, supervisor)
            meta = snapshot.metadata(state, _now(), alias)
            snapshot.validate_metadata(meta)
            # Do not let an idle station send already expired evidence even to
            # the temporary file. Rebuild under this same read lock first.
            inventory = snapshot.Inventory(meta[0] + PHOTO)
            rows = snapshot.capture(db, state)
            digest = _readback_digest(meta, snapshot.rebuild(rows, meta, inventory))
            check(next(rows, None) is None and meta[0] <= _now() < inventory.deadline)
            _authorize(root, state, admin, supervisor)
            created = False
            try:
                with partial.open("xb") as file:
                    created = True
                    expected = _write(
                        file, key, meta, snapshot.capture(db, state), inventory.deadline
                    )
                copy = _load(partial, key, expected)
                check(copy.digest == digest and copy.summary.inventory == inventory)
                _authorize(root, state, admin, supervisor)
                _fresh(copy.summary)
                # Same directory, Windows rename refuses an existing destination.
                partial.rename(path)
                created = False
                return copy.summary
            finally:
                if created:
                    partial.unlink(missing_ok=True)


def _locked_accounts(roster):
    # Retain attribution. No source verifier, password, lockout or grant can sign in.
    return {
        name: dict(
            role=role,
            enabled=False,
            salt=secrets.token_hex(16),
            verifier=secrets.token_hex(32),
            failures=0,
            retry=0,
        )
        for name, role in roster
    }


def _new_station(station, path):
    check(isinstance(station, Path) and station.is_absolute())
    check(".." not in station.parts)
    path = _file(path)
    dest = checked_local_path(station)
    folder = dest.parent.resolve(strict=True)
    check(folder.is_dir() and not vault._present(dest))
    dest = folder / dest.name
    _outside_station(folder)
    _separate(dest, path.parent)
    check(dest.name.casefold() != ".factoryvision")
    return dest, path


def _origin(image):
    return [image.meta[1], image.meta[0], image.meta[2], image.summary.fingerprint]


@contextmanager
def _stage(dest, path, key, image):
    """Rebuild and compare a new disabled station before the caller can enable access."""
    expected = image.summary.fingerprint
    roster = image.meta[3]
    _fresh(image.summary)
    dest.mkdir(mode=0o700, exist_ok=False)
    # A failed restore leaves an isolated, unusable destination for investigation.
    # No account may sign in before durable readback and the last deadline check.
    with vault.open_station(dest, create=True) as (db, state):
        received = _load(path, key, expected, (db, state))
        check(received == image)
        state["accounts"] = _locked_accounts(roster)
        state["events"] = image.meta[4]
        state["recovery"] = _origin(image)
    with vault.open_station(dest) as (db, state):
        check(state["events"] == image.meta[4])
        check(state["recovery"] == _origin(image))
        check(sorted([a, r["role"]] for a, r in state["accounts"].items()) == roster)
        check(not any(r["enabled"] for r in state["accounts"].values()))
        check(_readback_digest(image.meta, snapshot.capture(db, state)) == image.digest)
        _fresh(image.summary)
        yield state


def _receipt(state, deadline, event):
    """Bind the verified destination and its initial access policy to this activation."""
    origin = state["recovery"]
    roster = [[a, r["role"], r["enabled"]] for a, r in sorted(state["accounts"].items())]

    # Only compact commitments enter the local sealed state. Never export credentials,
    # the receipt or the disabled roster into the portable archive.
    def digest(value):
        return hashlib.sha256(_line([origin, deadline, event, value])).hexdigest()

    return {
        "version": 1,
        "activated": event[0],
        "deadline": deadline,
        "activation": digest("backup.restore"),
        "data": digest(sorted(state["stores"].items())),
        "access": digest(roster),
    }


def restore(station, path, key, expected, password, *, confirmed=False):
    """Recover into a private, absent directory only. Never merge with an existing station."""
    with _guard():
        check(confirmed is True)
        dest, path = _new_station(station, path)
        image = _load(path, key, expected)
        # A generated station rehearsal needs the separate destination and role checks.
        check(not any(event[2] == "migration.prepare" for event in image.meta[4]))
        admin = next(name for name, role in image.meta[3] if role == "administrator")
        fresh = access._account(admin, "administrator", password)
        with _stage(dest, path, key, image) as state:
            state["accounts"][admin] = fresh
            access._event(state, admin, "backup.restore", "ok", expected[:16])
            state["restore_receipt"] = _receipt(
                state, image.summary.inventory.deadline, state["events"][-1]
            )
            _fresh(image.summary)
        return replace(image.summary, restored=True)
