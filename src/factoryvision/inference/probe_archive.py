"""Private Windows profile archives for signed-in synthetic activity."""

import ctypes
import hashlib
import json
import os
import stat
from contextlib import contextmanager
from pathlib import Path

from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_audit as audit
from factoryvision.inference.probe_journal import checked_local_path

ENVIRONMENT = "FACTORYVISION_PROBE_ARCHIVE_DIR"
MAX_FILES = 8
_MAX_BYTES = 1024 * 1024
_MAGIC = b"FVAC1"


def _require(ok):
    if not ok:
        raise accounts.Denied()


class _Blob(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


def _dpapi(data, *, decrypt):
    """Use only the current Windows user. No UI, machine scope or plaintext fallback."""
    _require(os.name == "nt" and 0 < len(data) <= _MAX_BYTES)
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    free = ctypes.WinDLL("kernel32").LocalFree
    free.argtypes = [ctypes.c_void_p]
    free.restype = ctypes.c_void_p
    call = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    call.argtypes = [
        ctypes.POINTER(_Blob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.POINTER(_Blob),
    ]
    call.restype = ctypes.c_int
    buf = ctypes.create_string_buffer(data)
    source = _Blob(len(data), ctypes.addressof(buf))
    output = _Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN
        _require(call(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(output)))
        _require(output.data and 0 < output.size <= _MAX_BYTES)
        return ctypes.string_at(output.data, output.size)
    finally:
        if output.data:
            free(output.data)


def directory(root):
    path = Path(os.environ.get(ENVIRONMENT, ""))
    _require(os.name == "nt" and path.is_absolute())
    folder = checked_local_path(path).resolve(strict=True)
    _require(folder.is_dir())
    # The journal also permits RAM disks. An archive has to survive a restart.
    _require(ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) in (2, 3))
    separate = [root, os.environ.get("LOCALAPPDATA", ""), os.environ.get("USERPROFILE", "")]
    for setting in (audit.ENVIRONMENT, audit.REFERENCE_ENVIRONMENT):
        if setting in os.environ:
            separate.append(os.environ[setting])
    for location in separate:
        _require(Path(location).is_absolute())
        other = checked_local_path(Path(location)).resolve()
        _require(not folder.is_relative_to(other) and not other.is_relative_to(folder))
    return folder


def target(folder, number):
    _require(1 <= number <= MAX_FILES)
    return checked_local_path(folder / f"activity-{number:04d}.fvac")


def destination(folder):
    info = folder.stat()
    _require(info.st_ino)
    return hashlib.sha256(
        os.fsencode(os.path.normcase(folder)) + f"/{info.st_dev}/{info.st_ino}".encode("ascii")
    ).digest()


def _open_locked(path, flags):
    """Hold the verified file against writes and removal until the receipt commits."""
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateFileW
    create.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    create.restype = ctypes.c_void_p
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, FILE_FLAG_OPEN_REPARSE_POINT
    handle = create(path, 0x80000000, 1, None, 3, 0x00200000, None)
    _require(handle != ctypes.c_void_p(-1).value)
    try:
        return msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
    except OSError:
        kernel.CloseHandle(ctypes.c_void_p(handle))
        raise


@contextmanager
def _read(path):
    info = path.lstat()
    _require(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and 0 < info.st_size <= _MAX_BYTES)
    with open(path, "rb", opener=_open_locked) as stream:
        _require(os.path.samestat(info, os.fstat(stream.fileno())))
        data = stream.read(_MAX_BYTES + 1)
        _require(len(data) == info.st_size and data.startswith(_MAGIC))
        yield data


def _header(seed, number, through, head, stamp, actor):
    return [hashlib.sha256(seed).hexdigest(), number, through, head.hex(), stamp, actor.hex()]


def write(held, folder, seed, receipt, rows):
    """Exclusive publication. Never adopt or overwrite an earlier or partial file."""
    path = target(folder, receipt[0])
    payload = json.dumps([_header(seed, *receipt), rows], separators=(",", ":")).encode("ascii")
    sealed = _MAGIC + _dpapi(payload, decrypt=False)
    _require(len(sealed) <= _MAX_BYTES)
    with path.open("xb", buffering=0) as stream:
        _require(stream.write(sealed) == len(sealed))
        os.fsync(stream.fileno())
    saved = held.enter_context(_read(path))
    _require(saved == sealed and _dpapi(saved[len(_MAGIC) :], decrypt=True) == payload)
    return hashlib.sha256(saved).digest()


def load(folder, seed, receipt):
    *fields, digest = receipt
    with _read(target(folder, fields[0])) as data:
        _require(hashlib.sha256(data).digest() == digest)
        payload = _dpapi(data[len(_MAGIC) :], decrypt=True)
    header, rows = json.loads(payload)
    _require(header == _header(seed, *fields) and type(rows) is list and 0 < len(rows) <= 2048)
    for n, stamp, actor, action, slot, pattern, result, events, covered, snapshot in rows:
        _require(all(type(v) is int for v in (n, stamp, slot, events, covered)))
        _require(all(type(v) is str for v in (actor, action, pattern, result, snapshot)))
        yield (
            n,
            stamp,
            bytes.fromhex(actor),
            action,
            slot,
            pattern,
            result,
            events,
            covered,
            bytes.fromhex(snapshot),
        )
