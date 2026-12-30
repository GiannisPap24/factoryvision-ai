"""6C. Compare two pinned app wheels in memory. Never unpack or import either one."""

import base64
import csv
import hashlib
import io
import ntpath
import re
import stat
import zipfile
import zlib
from dataclasses import dataclass, field
from pathlib import Path

from factoryvision import station_check as station

_MAX_WHEEL = 16 * 1024**2
_INFO = station.DIST + "/"
_RECORD = _INFO + "RECORD"
_HEADERS = {_INFO + name for name in ("METADATA", "WHEEL", "entry_points.txt")}
_ALLOWED = {".py", ".md", ".json", ".toml", ".ttf", ".txt", ".css", ".webp", ".mjs"}
_PROTECTED = (
    "factoryvision/inference/",
    "factoryvision/robustness/",
    "factoryvision/app/model_cards/",
    "factoryvision/app/fonts/",
    _INFO + "licenses/",
)


def _require(ok):
    if not ok:
        raise ValueError("Package comparison unavailable.")


@dataclass(frozen=True)
class Release:
    fingerprint: str
    baseline: str
    entries: dict[str, str] = field(repr=False)
    data: bytes = field(repr=False)


def _entry(info):
    name = info.filename
    _require(name == info.orig_filename and len(name) <= 240)
    _require(info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED))
    _require(not info.flag_bits & 1 and not info.is_dir())
    _require(stat.S_IFMT(info.external_attr >> 16) in (0, stat.S_IFREG))
    for part in name.split("/"):
        _require(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part) and not ntpath.isreserved(part))
    if name.startswith("factoryvision/"):
        # Only the bundled accessibility helper uses a plain .js suffix.
        _require("__pycache__" not in name.split("/"))
        _require(
            Path(name).suffix in _ALLOWED or name == "factoryvision/app/widget_accessibility.js"
        )
    else:
        _require(name in _HEADERS or name == _RECORD or name in station.REQUIRED)
    limit = station.MAX_RECORD if name == _RECORD else station.MAX_FILE
    _require(0 <= info.file_size <= limit)


def _verify_record(record, actual):
    listed = set()
    for name, checksum, size in csv.reader(io.StringIO(record.decode("utf-8")), strict=True):
        _require(name not in listed)
        listed.add(name)
        if name == _RECORD:
            _require(not checksum and not size)
        else:
            _require(name in actual and actual[name] == (checksum, size))
    _require(listed == actual.keys() | {_RECORD})


def inspect(data, expected):
    _require(type(data) is bytes and 0 < len(data) <= _MAX_WHEEL)
    _require(hashlib.sha256(data).hexdigest() == expected)
    actual = {}
    seen = set()
    total = 0
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            _require(len(archive.infolist()) <= 1024)
            for info in archive.infolist():
                _entry(info)
                name = info.filename
                _require(name.casefold() not in seen)
                seen.add(name.casefold())
                total += info.file_size
                _require(total <= station.MAX_TOTAL)
                content = archive.read(info)
                _require(len(content) == info.file_size)
                if name != _RECORD:
                    digest = base64.urlsafe_b64encode(hashlib.sha256(content).digest())
                    actual[name] = ("sha256=" + digest.decode().rstrip("="), str(len(content)))
            _require(actual.keys() >= station.REQUIRED | _HEADERS and _RECORD in archive.namelist())
            _verify_record(archive.read(_RECORD), actual)
    except (csv.Error, zipfile.BadZipFile, RuntimeError, zlib.error, EOFError):
        raise ValueError("Invalid wheel.") from None
    entries = {name: checksum.removeprefix("sha256=") for name, (checksum, _) in actual.items()}
    files = {k: v for k, v in entries.items() if k not in _HEADERS}
    return Release(expected, station.baseline_id(files), entries, data)


def load(previous, candidate):
    """Fixed local copies and separately supplied digests, under trusted custody."""
    root = Path.cwd()
    station.check_local_root(root)
    result = []
    for stem, expected in (("previous", previous), ("candidate", candidate)):
        _require(re.fullmatch("[0-9a-f]{64}", expected))
        result.append(inspect(station.read_member(root, stem + ".whl", _MAX_WHEEL), expected))
    return tuple(result)


def compare(previous, candidate):
    a, b = previous.entries, candidate.entries
    added = b.keys() - a.keys()
    removed = a.keys() - b.keys()
    changed = {k for k in a.keys() & b.keys() if a[k] != b[k]}
    different = added | removed | changed
    prefixes = tuple(k.casefold() for k in _PROTECTED)
    protected = sum(k.casefold().startswith(prefixes) or k in _HEADERS for k in different)
    if protected:
        status = "PROTECTED_CHANGE"
    elif previous.baseline == candidate.baseline:
        status = "SAME_BUILD"
    else:
        status = "REVIEW_REQUIRED"
    return {
        "schema": "release-comparison-v1",
        "status": status,
        "previous_id": previous.baseline,
        "candidate_id": candidate.baseline,
        "added": len(added),
        "removed": len(removed),
        "changed": len(changed),
        "protected_changes": protected,
        "packages_executed": False,
        "deployment_allowed": False,
    }


def verify(previous, candidate, target):
    """Match the current installation to the intended side of a reviewed pair."""
    result = compare(previous, candidate)
    _require(target in ("previous", "candidate") and result["status"] == "REVIEW_REQUIRED")
    installed = station.report(result[target + "_id"])
    found = "unverified"
    if installed["installation_status"] in ("BASELINE_MATCHES", "BASELINE_MISMATCH"):
        found = next(
            (
                name
                for name in ("previous", "candidate")
                if installed["baseline_id"] == result[name + "_id"]
            ),
            "other",
        )
    return {
        "schema": "release-verification-v1",
        "target": target,
        "observed": found,
        "status": installed["installation_status"],
        "verified_entries": installed["verified_entries"],
        "deployment_allowed": False,
    }
