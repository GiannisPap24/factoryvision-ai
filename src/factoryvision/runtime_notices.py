"""6C. Bounded comparison of the Windows app's dependency metadata and notices."""

import hashlib
import json
import os
import re
import stat
import sysconfig
from pathlib import Path

from factoryvision.station_check import DIST, _plain, check_local_root, read_member

_REFERENCE = Path(__file__).with_suffix(".json")
_REFERENCE_SHA256 = "c24a3bba588a72bf331ca5e5e2f1a8f9ba729b86a68b5ec4284ff6633d0e4aa6"
_NOTICE = re.compile(r"(?:AUTHORS|LICENSE|COPYING|NOTICE|COPYRIGHT|LICENCE)(?:[.-].+)?", re.I)


def _require(ok):
    if not ok:
        raise ValueError("Runtime inventory unavailable.")


def _reference():
    check_local_root(_REFERENCE.parent)
    raw = read_member(_REFERENCE.parent, _REFERENCE.name, 64 * 1024)
    _require(hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() == _REFERENCE_SHA256)
    profile = json.loads(raw)
    _require(type(profile) is dict and len(profile) == 48)
    for name, row in profile.items():
        _require(re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name))
        _require(type(row) is dict and row.keys() == {"version", "notices", "digest"})
        _require(type(row["version"]) is str and re.fullmatch(r"[0-9.]+(?:\+cpu)?", row["version"]))
        _require(type(row["notices"]) is int and 0 <= row["notices"] <= 256)
        _require(type(row["digest"]) is str and re.fullmatch("[a-f0-9]{64}", row["digest"]))
    return profile


def _index(root, profile):
    # Inspect directory names only. Never read or report an unlisted package's metadata.
    found = {name: [] for name in profile}
    extras = 0
    with os.scandir(root) as entries:
        for index, item in enumerate(entries, 1):
            _require(index <= 2048)
            stem = item.name.lower()
            if stem.endswith(".egg-info"):
                extras += 1
                continue
            if not stem.endswith(".dist-info"):
                continue
            package, _, _version = stem.removesuffix(".dist-info").rpartition("-")
            key = re.sub("[-_.]+", "-", package)
            if key in found:
                found[key].append(item.name)
            elif item.name != DIST:
                extras += 1
    return found, extras


def _fingerprint(folder):
    check_local_root(folder)
    pending = [folder]
    files = {}
    seen = 0
    remaining = 4 * 1024**2
    while pending:
        parent = pending.pop()
        with os.scandir(parent) as entries:
            for item in entries:
                seen += 1
                _require(seen <= 1024)
                path = Path(item.path)
                rel = path.relative_to(folder)
                if (
                    rel.parts[0] != "licenses"
                    and rel.name != "METADATA"
                    and not _NOTICE.fullmatch(rel.name)
                ):
                    continue
                info = _plain(path)
                if stat.S_ISDIR(info.st_mode):
                    _require(rel.parts[0] == "licenses" and len(rel.parts) <= 24)
                    pending.append(path)
                    continue
                _require(stat.S_ISREG(info.st_mode))
                data = read_member(folder, rel.as_posix(), min(1024**2, remaining))
                remaining -= len(data)
                files[rel.as_posix()] = hashlib.sha256(data).hexdigest()
    _require("METADATA" in files)
    manifest = json.dumps(files, sort_keys=True, separators=(",", ":")).encode("ascii")
    return len(files) - 1, hashlib.sha256(manifest).hexdigest()


def _inspect(root, name, reference, matches):
    if not matches:
        return "missing"
    if len(matches) != 1:
        return "ambiguous"
    expected = name.replace("-", "_") + "-" + reference["version"] + ".dist-info"
    if matches[0] != expected:
        return "version_mismatch"
    try:
        count, digest = _fingerprint(root / expected)
    except (OSError, ValueError):
        return "unavailable"
    if (count, digest) != (reference["notices"], reference["digest"]):
        return "files_changed"
    return "match" if count else "no_notice"


def report():
    """Compare only the interpreter's own purelib directory. Do not import dependencies."""
    root = Path(sysconfig.get_path("purelib"))
    check_local_root(root)
    profile = _reference()
    found, extras = _index(root, profile)
    rows = []
    verified = 0
    issues = 0
    for name, reference in profile.items():
        status = _inspect(root, name, reference, found[name])
        if status in {"match", "no_notice"}:
            verified += reference["notices"]
        else:
            issues += 1
        rows.append(
            {
                "component": name,
                "expected_version": reference["version"],
                "expected_notices": reference["notices"],
                "status": status,
            }
        )
    return {
        "schema": "runtime-notices-v1",
        "status": "REVIEW_ENVIRONMENT" if issues or extras else "INVENTORY_MATCH",
        "components": rows,
        "discrepancies": issues,
        "additional_distributions": extras,
        "matching_notices": verified,
        "without_notice": sum(row["status"] == "no_notice" for row in rows),
        "redistribution_review_required": True,
        "dependency_code_verified": False,
        "deployment_allowed": False,
    }
