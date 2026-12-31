"""Read-only, offline check of an installed FactoryVision app wheel on Windows."""

import base64
import csv
import ctypes
import hashlib
import io
import json
import ntpath
import os
import re
import stat
import sys
import sysconfig
import tempfile
from importlib import metadata
from pathlib import Path

# Reviewed app profile from pyproject.toml and uv.lock. Revisit on dependency changes.
PROFILE = {
    "factoryvision-ai": "0.1.0",
    "torch": "2.14.1+cpu",
    "torchvision": "0.29.1+cpu",
    "numpy": "2.5.4",
    "pillow": "13.0.0",
    "scikit-learn": "1.9.1",
    "streamlit": "1.66.1",
    "pandas": "3.0.6",
    "reportlab": "5.2.0",
}
DIST = f"factoryvision_ai-{PROFILE['factoryvision-ai']}.dist-info"
REQUIRED = {
    "factoryvision/__init__.py",
    "factoryvision/readiness.py",
    "factoryvision/station_check.py",
    "factoryvision/integration_drill.py",
    "factoryvision/domain/evidence_review.py",
    "factoryvision/domain/handoff_simulation.py",
    "factoryvision/inference/model_registry.py",
    "factoryvision/app/ui.py",
    "factoryvision/app/el.json",
    "factoryvision/app/fonts/LICENSE.txt",
    f"{DIST}/licenses/LICENSE",
    f"{DIST}/licenses/src/factoryvision/app/fonts/LICENSE.txt",
}
MAX_RECORD = 512 * 1024
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 64 * 1024 * 1024


def _check(ok):
    if not ok:
        raise ValueError("Installed record unavailable or inconsistent.")


def _plain(path):
    info = path.lstat()
    _check(not stat.S_ISLNK(info.st_mode))
    _check(not getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)
    return info


def read_member(root, name, limit):
    path = root
    for part in name.split("/"):
        _check(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part) and not ntpath.isreserved(part))
        path /= part
        info = _plain(path)
    _check(stat.S_ISREG(info.st_mode) and info.st_size <= limit)
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    _check(len(data) == info.st_size)
    return data


def _local_drive(anchor):
    return os.name == "nt" and ctypes.windll.kernel32.GetDriveTypeW(anchor) in (2, 3, 6)


def trial_root():
    # Avoid tempfile's automatic write probes on an unchecked drive.
    root = Path(tempfile.tempdir or os.environ.get("TEMP", ""))
    check_local_root(root)
    return root


def check_local_root(root):
    _check(root.is_absolute() and not root.drive.startswith(("\\\\", "//")))
    _check(_local_drive(root.anchor) and ".." not in root.parts)
    for path in (*reversed(root.parents), root):
        _check(stat.S_ISDIR(_plain(path).st_mode))


def _inventory(root):
    # Stay in the two wheel-owned trees. Never follow a redirected directory.
    pending = [root / "factoryvision", root / DIST / "licenses"]
    names = set()
    count = 0
    while pending:
        parent = pending.pop()
        _check(stat.S_ISDIR(_plain(parent).st_mode))
        with os.scandir(parent) as entries:
            for entry in entries:
                path = Path(entry.path)
                count += 1
                _check(count <= 2048)
                info = _plain(path)
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                else:
                    _check(stat.S_ISREG(info.st_mode))
                    if path.parent.name != "__pycache__" or path.suffix != ".pyc":
                        names.add(path.relative_to(root).as_posix())
    return names


def _digest(root, name, size):
    data = read_member(root, name, size)
    _check(len(data) == size)
    return base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode("ascii").rstrip("=")


def _manifest(root, record):
    """Check package files and licenses. Never follow RECORD scripts or arbitrary paths."""
    _check(record and len(record) <= MAX_RECORD)
    seen = set()
    digests = {}
    total = 0
    for n, (name, checksum, length) in enumerate(csv.reader(io.StringIO(record), strict=True)):
        _check(n < 1024 and name.casefold() not in seen)
        seen.add(name.casefold())
        if not name.startswith(("factoryvision/", f"{DIST}/licenses/")):
            continue
        if "/__pycache__/" in name and name.endswith(".pyc") and not checksum and not length:
            continue
        _check(re.fullmatch(r"[0-9]{1,8}", length))
        size = int(length)
        total += size
        _check(size <= MAX_FILE and total <= MAX_TOTAL)
        digest = _digest(root, name, size)
        _check(checksum == "sha256=" + digest)
        digests[name] = digest
    _check(REQUIRED <= digests.keys() == _inventory(root))
    return digests


def baseline_id(digests):
    """Same identity for the inspected wheel and the installed package."""
    manifest = ["station-check-v1", "win-amd64", "cpython-3.14.10", PROFILE, digests]
    return hashlib.sha256(json.dumps(manifest, sort_keys=True).encode("ascii")).hexdigest()


def _installed():
    dist = metadata.distribution("factoryvision-ai")
    root = Path(dist.locate_file(""))
    _check(root.is_absolute() and root / "factoryvision" == Path(__file__).parent)
    check_local_root(root)
    record = read_member(root, f"{DIST}/RECORD", MAX_RECORD)
    return _manifest(root, record.decode("utf-8"))


def _version_matches(package, pinned):
    try:
        return metadata.version(package) == pinned
    except metadata.PackageNotFoundError:
        return False


def report(expected=None):
    if expected is not None and not re.fullmatch("[0-9a-f]{64}", expected):
        raise ValueError("Invalid baseline.")
    runtime = (
        sysconfig.get_platform() == "win-amd64"
        and sys.implementation.name == "cpython"
        and sys.version_info[:3] == (3, 14, 10)
    )
    drift = [name for name, pin in PROFILE.items() if not _version_matches(name, pin)]
    result = {
        "schema": "station-check-v1",
        "installation_status": "PROFILE_MISMATCH",
        "runtime_matches": runtime,
        "scope": "app_package_and_licenses_except_bytecode",
        "dependencies_checked": "versions_only",
        "package_version_mismatches": drift,
        "verified_entries": 0,
        "baseline_id": None,
        "comparison_requested": expected is not None,
        "deployment_allowed": False,
    }
    if not runtime or drift:
        return result
    try:
        digests = _installed()
    except (OSError, ValueError, csv.Error, metadata.PackageNotFoundError):
        return {**result, "installation_status": "RECORD_UNAVAILABLE_OR_INVALID"}
    baseline = baseline_id(digests)
    status = "RECORD_MATCHES"
    if expected is not None:
        status = "BASELINE_MATCHES" if expected == baseline else "BASELINE_MISMATCH"
    return {
        **result,
        "installation_status": status,
        "verified_entries": len(digests),
        "baseline_id": baseline,
    }
