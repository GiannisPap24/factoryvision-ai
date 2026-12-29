"""Bounded append-only event history for a separately retained synthetic Demo log."""

import os
import stat
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path
from struct import Struct

from factoryvision.inference.capture_probe import CONDITIONS
from factoryvision.inference.probe_journal import checked_local_path

ENVIRONMENT = "FACTORYVISION_PROBE_AUDIT_DIR"
REFERENCE_ENVIRONMENT = "FACTORYVISION_PROBE_REFERENCE_DIR"
FILENAME = "probe-events-v1.fva"
_MAGIC = b"FVA1"
_HEADER = len(_MAGIC) + 64
_BODY = Struct(">HBBBB32s")
_SIZE = _BODY.size + 32
# Initial binding plus reserve, possible dispatch, cancellation and final state.
_LIMIT = _HEADER + (1 + 4 * 64) * _SIZE
_STATES = (
    "reserved",
    "dispatched",
    "cancelling",
    "succeeded",
    "failed",
    "cancelled",
    "timed_out",
    "interrupted",
    "unknown",
)


class AuditError(OSError):
    """No filesystem details cross the operator boundary."""

    def __init__(self):
        super().__init__("Check the original independent activity log.")


def _require(ok):
    if not ok:
        raise AuditError()


@contextmanager
def _safe():
    try:
        yield
    except (OSError, ValueError, OverflowError):
        raise AuditError() from None


def _local(path):
    _require(Path(path).is_absolute())
    return checked_local_path(Path(path))


def _digest_path(path):
    return sha256(os.fsencode(os.path.normcase(path))).digest()


def _file(directory, root):
    directory = _local(directory)
    _require(directory.is_dir())
    if root is not None:
        # The independent copy must not belong to either monitored storage tree.
        for parent in (root, os.environ.get("LOCALAPPDATA", ""), os.environ.get("USERPROFILE", "")):
            _require(not directory.resolve(strict=True).is_relative_to(_local(parent).resolve()))
    path = checked_local_path(directory / FILENAME)
    return path


def _fingerprint(path, file):
    info = os.fstat(file.fileno())
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_ino)
    _require(os.path.samestat(info, checked_local_path(path).lstat()))
    return _digest_path(path) + f"{info.st_dev}/{info.st_ino}".encode("ascii")


def prepare(directory, root):
    """Explicit owner action. Never truncate, recreate on startup or import a log."""
    with _safe():
        path = _file(directory, root)
        with path.open("xb", buffering=0) as file:
            prefix = _MAGIC + _digest_path(_local(root))
            header = prefix + sha256(prefix + _fingerprint(path, file)).digest()
            _require(file.write(header) == _HEADER)
            os.fsync(file.fileno())


def _event(index, slot, pattern, state, charged, previous):
    _require(1 <= index <= 256 and 1 <= slot <= 64)
    _require(pattern < len(CONDITIONS) and state < len(_STATES) and charged in (0, 1))
    target = _STATES[state]
    if target == "reserved":
        _require(not charged and slot == (previous["slot"] + 1 if previous else 1))
        if previous:
            _require(
                previous["intended_state"] in ("succeeded", "cancelled", "timed_out", "failed")
            )
    else:
        _require(previous is not None and slot == previous["slot"])
        _require(CONDITIONS[pattern] == previous["condition"])
        prior = previous["intended_state"]
        _require(prior in ("reserved", "dispatched", "cancelling"))
        if target == "dispatched":
            _require(prior == "reserved" and charged)
        else:
            _require(charged == previous["dispatch_possible"])
            if prior == "cancelling":
                _require(target in ("cancelled", "interrupted", "unknown"))
            if target == "succeeded":
                _require(charged)
    return dict(
        sequence=index,
        slot=slot,
        condition=CONDITIONS[pattern],
        intended_state=target,
        dispatch_possible=bool(charged),
    )


def _read(path, file, root):
    file.seek(0)
    raw = file.read(_LIMIT + 1)
    _require(_HEADER <= len(raw) <= _LIMIT and raw.startswith(_MAGIC))
    _require((len(raw) - _HEADER) % _SIZE == 0)
    prefix, head = raw[: _HEADER - 32], raw[_HEADER - 32 : _HEADER]
    _require(head == sha256(prefix + _fingerprint(path, file)).digest())
    if root is not None:
        _require(prefix == _MAGIC + _digest_path(_local(root)))
    return decode_history(raw)


def decode_history(raw):
    """Validate a bounded event chain after checking the file or portable envelope."""
    _require(_HEADER <= len(raw) <= _LIMIT and raw.startswith(_MAGIC))
    _require((len(raw) - _HEADER) % _SIZE == 0)
    head = raw[_HEADER - 32 : _HEADER]
    events = []
    digests = []
    for index, start in enumerate(range(_HEADER, len(raw), _SIZE)):
        body = raw[start : start + _BODY.size]
        head = sha256(head + body).digest()
        _require(head == raw[start + _BODY.size : start + _SIZE])
        number, slot, pattern, state, charged, digest = _BODY.unpack(body)
        _require(number == index)
        digests.append(digest)
        if index:
            previous = events[-1] if events else None
            events.append(_event(number, slot, pattern, state, charged, previous))
        else:
            _require((slot, pattern, state, charged) == (0, 0, 0, 0))
    return raw, digests, events


def _existing(path):
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size <= _LIMIT)


def inspect_log(directory, *, unused_root=None):
    """Read the independent side even if the workspace or original profile is gone."""
    with _safe():
        path = _file(directory, unused_root)
        _existing(path)
        with path.open("rb", buffering=0) as file:
            _, digests, events = _read(path, file, unused_root)
        if unused_root is not None:
            _require(not digests)
        return {
            "schema": "synthetic-probe-audit-v1",
            "source": "synthetic",
            "inference_executed": False,
            "bound": bool(digests),
            "workspace_verified": False,
            "event_count": len(events),
            "events": events,
        }


def read_bound_history(directory, root):
    """Read the binding and each transition for comparison under a workspace read lock."""
    with _safe():
        path = _file(directory, root)
        _existing(path)
        with path.open("rb", buffering=0) as file:
            raw, digests, events = _read(path, file, root)
        _require(bool(digests))
        return raw, digests, events


class ReferenceUnavailable(RuntimeError):
    """The owner-held copy is missing, unsuitable or unreadable."""


class ReferenceMismatch(RuntimeError):
    """The verified live history does not contain the supplied copy as a prefix."""


def compare_reference(directory, live_directory, root, verified):
    """Compare a retained copy with the exact bytes verified under the database lock."""
    try:
        path = _file(directory, root)
        live = _file(live_directory, root)
        location = path.parent.resolve(strict=True)
        active = live.parent.resolve(strict=True)
        _require(not (location.is_relative_to(active) or active.is_relative_to(location)))
        _existing(path)
        # A copy retains the original binding. Never open it as a new live journal.
        with path.open("rb", buffering=0) as file:
            info = os.fstat(file.fileno())
            _require(not os.path.samestat(info, live.lstat()))
            _fingerprint(path, file)
            data = file.read(_LIMIT + 1)
            _require(len(data) == info.st_size and len(data) <= _LIMIT)
            _require(data.startswith(_MAGIC))
            # The first entry only binds the journal. Require at least one actual event.
            count, remainder = divmod(len(data) - _HEADER, _SIZE)
            _require(count >= 2 and not remainder)
            _fingerprint(path, file)
            file.seek(0)
            _require(file.read(_LIMIT + 1) == data)
    except (OSError, ValueError, OverflowError):
        raise ReferenceUnavailable() from None
    # Compare every byte, including the original binding and intermediate digests.
    if not verified.startswith(data):
        raise ReferenceMismatch()
    return count - 1


class _Writer:
    """Only the exclusive journal owner appends. Every append precedes local seals."""

    def __init__(self, path, file, root, new):
        self.path, self.file = path, file
        self.raw, digests, events = _read(path, file, root)
        self.digest = digests[-1] if digests else None
        self.previous = events[-1] if events else None
        _require((self.digest is None) == new)

    def verify(self, digest):
        _require(self.digest == digest)
        return self.raw[-32:]

    def _unchanged(self):
        _fingerprint(self.path, self.file)
        self.file.seek(0)
        _require(self.file.read(_LIMIT + 1) == self.raw)

    def append(self, digest, record=None):
        with _safe():
            self._unchanged()
            index = (len(self.raw) - _HEADER) // _SIZE
            _require(len(self.raw) + _SIZE <= _LIMIT and (index == 0) == (record is None))
            fields = (0, 0, 0, 0)
            if record is not None:
                fields = (
                    record.slot,
                    CONDITIONS.index(record.condition),
                    _STATES.index(record.state),
                    record.charged,
                )
                self.previous = _event(index, *fields, self.previous)
            body = _BODY.pack(index, *fields, digest)
            head = sha256(self.raw[-32:] + body).digest()
            _require(self.file.write(body + head) == _SIZE)
            os.fsync(self.file.fileno())
            self.raw += body + head
            self._unchanged()
            self.digest = digest
            return head


@contextmanager
def writer(directory, root, *, new):
    if directory is None:
        yield None
        return
    with _safe():
        path = _file(directory, root)
        _existing(path)
        # O_APPEND without O_CREAT. A missing file must stay missing.
        flags = os.O_RDWR | os.O_APPEND | getattr(os, "O_BINARY", 0)
        file = os.fdopen(os.open(path, flags), "r+b", buffering=0)
    with file:
        with _safe():
            log = _Writer(path, file, root, new)
        yield log
