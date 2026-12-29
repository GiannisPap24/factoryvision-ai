"""Private, offline drill of an enrolled synthetic station. No activation or worker."""

import json
import os
import secrets
import stat
import struct
import tempfile
import threading
import time
from contextlib import contextmanager, suppress
from dataclasses import dataclass
from pathlib import Path
from shutil import disk_usage

from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_archive as archive
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_backup as backup
from factoryvision.inference.probe_backup_cipher import InvalidBackup, require
from factoryvision.inference.probe_journal import checked_local_path

_FILE = accounts.DIRECTORY / "recovery-check.v1"
_FORMAT = struct.Struct(">4s32s32s32sQQQH")
_MAX_BYTES = 4096


@dataclass(frozen=True)
class Point:
    fingerprint: str
    created: int
    checked: int
    drilled: int | None
    events: int


@dataclass(frozen=True)
class Health:
    storage: tuple[tuple[str, int | None], ...]
    point: Point | None
    status: str
    history: str


def _admin(root, session):
    require(session is not None)
    accounts.require(root, session, "administrator")


def _storage(root):
    locations = [("Workspace", root), ("Windows profile", os.environ.get("LOCALAPPDATA"))]
    for label, name in (("Event log", audit.ENVIRONMENT), ("Archives", archive.ENVIRONMENT)):
        if name in os.environ:
            locations.append((label, os.environ[name]))
    for label, name in locations:
        try:
            yield label, disk_usage(backup._checked_folder(Path(name))).free
        except (OSError, ValueError, TypeError, InvalidBackup):
            yield label, None


def _binding(root):
    # The account directory's identity changes even when the path is reused.
    return archive.destination(checked_local_path(root / accounts.DIRECTORY))


def _read(root, temporary=None):
    path = checked_local_path(temporary if temporary is not None else root / _FILE)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= _MAX_BYTES)
    with open(path, "rb", opener=archive._open_locked) as source:
        require(os.path.samestat(info, os.fstat(source.fileno())))
        raw = source.read(_MAX_BYTES + 1)
    require(len(raw) == info.st_size)
    data = archive._dpapi(raw, decrypt=True)
    require(len(data) == _FORMAT.size)
    magic, binding, content, fingerprint, created, checked, drilled, events = _FORMAT.unpack(data)
    require(magic == b"FVH1" and binding == _binding(root))
    require(0 < created <= checked <= int(time.time()) and 0 < events <= 256)
    require(not drilled or created <= drilled <= checked)
    return Point(fingerprint.hex(), created, checked, drilled or None, events), content


def _save(root, session, point, content, prior):
    path = checked_local_path(root / _FILE)
    payload = _FORMAT.pack(
        b"FVH1",
        _binding(root),
        content,
        bytes.fromhex(point.fingerprint),
        point.created,
        point.checked,
        point.drilled or 0,
        point.events,
    )
    sealed = archive._dpapi(payload, decrypt=False)
    require(len(sealed) <= _MAX_BYTES and archive._dpapi(sealed, decrypt=True) == payload)
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
            temporary = Path(out.name)
            require(out.write(sealed) == len(sealed))
            out.flush()
            os.fsync(out.fileno())
        require(_read(root, temporary) == (point, content))
        _admin(root, session)
        require(_read(root) == prior)
        # Atomic publication is the last operation after verified readback.
        temporary.replace(path)
        temporary = None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def _live(root, session):
    return backup._contents(json.loads(backup._capture(root, session)))


def health(root, session):
    """Report a historical verification. Matching contents do not prove present custody."""
    _admin(root, session)
    storage = tuple(_storage(root))
    history = "unavailable"
    live = None
    # History must remain independently observable with a missing or damaged receipt.
    if audit.ENVIRONMENT not in os.environ:
        history = "disabled"
    elif audit.REFERENCE_ENVIRONMENT not in os.environ:
        with suppress(Exception), backup._station():
            data = json.loads(backup._capture(root, session))
            live = backup._contents(data)
            history = "consistent" if data[3] and data[3][2] else "empty"
    point = None
    status = "unrecorded"
    try:
        saved = _read(root)
        if saved:
            point, content = saved
            status = "unavailable" if live is None else "matching" if content == live else "changed"
    except Exception:
        # Never expose a private filename, driver message or an unverified match.
        status = "unavailable"
    _admin(root, session)
    return Health(storage, point, status, history)


@contextmanager
def _isolated_folders(base):
    # CLI-only. Never redirect a running app's station or another thread's storage.
    require(threading.current_thread() is threading.main_thread() and threading.active_count() == 1)
    names = ("LOCALAPPDATA", "USERPROFILE", audit.ENVIRONMENT, archive.ENVIRONMENT)
    before = {n: os.environ.get(n) for n in names}
    try:
        for index, name in enumerate(names):
            folder = base / str(index)
            folder.mkdir(mode=0o700)
            os.environ[name] = str(folder)
        yield
    finally:
        for name, value in before.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value


def _rehearse(root, path, reference, scratch, image):
    folder = backup._checked_folder(scratch)
    backup._separate(folder, root.resolve(), path.parent, reference.resolve())
    for name in ("LOCALAPPDATA", "USERPROFILE", audit.ENVIRONMENT, archive.ENVIRONMENT):
        if name in os.environ:
            backup._separate(folder, backup._checked_folder(Path(os.environ[name])))
    require(disk_usage(folder).free > 0)
    with tempfile.TemporaryDirectory(dir=folder, prefix="fv-rehearsal-") as directory:
        base = checked_local_path(Path(directory))
        with _isolated_folders(base):
            target = base / "pending"
            backup._stage_restore(target, image, secrets.token_urlsafe(32))
            marker = target / accounts._MARKER
            require(not marker.exists() and marker.with_suffix(".pending").is_file())
    require(not base.exists())


def check(root, session, path, key, expected, *, reference, scratch=None):
    """Offline only. Require the exact retained history and current portable contents."""
    with backup._station():
        _admin(root, session)
        require(reference is not None and audit.ENVIRONMENT in os.environ)
        path = backup._paths(root, path, reference)
        image = backup._load(path, key, expected, reference)
        require(image.retained and image.retained == len(image.events))
        require(image.summary.created <= int(time.time()))
        require(all(free for _, free in _storage(root)) and disk_usage(path.parent).free > 0)
        require(image.contents == _live(root, session))
        prior = _read(root)
        if prior:
            require(prior[0].created <= image.summary.created)
        if scratch is not None:
            _rehearse(root, path, reference, scratch, image)
        # Re-read all three sources after a potentially lengthy reconstruction.
        checked = backup._load(path, key, expected, reference)
        require(checked.retained == image.retained and checked.summary == image.summary)
        require(checked.contents == image.contents == _live(root, session))
        now = int(time.time())
        require(image.summary.created <= now and (not prior or prior[0].checked <= now))
        last = prior[0].drilled if prior and prior[0].fingerprint == expected else None
        point = Point(
            expected,
            image.summary.created,
            now,
            now if scratch is not None else last,
            image.retained,
        )
        _admin(root, session)
        _save(root, session, point, image.contents, prior)
        return point
