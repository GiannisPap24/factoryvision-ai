"""Fictional wheel records and dependency metadata, isolated from the real station."""

import base64
import hashlib
import json
import stat
import tomllib
from pathlib import Path
from types import SimpleNamespace

import pytest

from factoryvision import readiness
from factoryvision import station_check as checks


def test_approved_profile_tracks_the_app_and_lock():
    root = Path(__file__).parents[1]
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    lock = tomllib.loads((root / "uv.lock").read_text(encoding="utf-8"))
    names = {p["name"]: p["version"] for p in lock["package"]}
    assert {key: names[key] for key in checks.PROFILE} == checks.PROFILE
    assert {
        dep.split("=")[0].split(">")[0]
        for dep in (*project["dependencies"], *project["optional-dependencies"]["app"])
    } == set(checks.PROFILE) - {project["name"]}


@pytest.fixture
def wheel(tmp_path, monkeypatch):
    lines = []
    for name in sorted(checks.REQUIRED):
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        data = name.encode()
        p.write_bytes(data)
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
        lines.append(f"{name},sha256={digest},{len(data)}")
    record = tmp_path / checks.DIST / "RECORD"
    lines.extend(["../../Scripts/factoryvision.exe,,", f"{checks.DIST}/RECORD,,"])
    record.write_text("\n".join(lines), encoding="utf-8")
    monkeypatch.setattr(checks, "__file__", str(tmp_path / "factoryvision/station_check.py"))
    monkeypatch.setattr(
        checks,
        "sys",
        SimpleNamespace(implementation=SimpleNamespace(name="cpython"), version_info=(3, 14, 10)),
    )
    monkeypatch.setattr(checks.sysconfig, "get_platform", lambda: "win-amd64")
    monkeypatch.setattr(checks.metadata, "version", checks.PROFILE.__getitem__)
    dist = SimpleNamespace(locate_file=lambda x: tmp_path / x)
    monkeypatch.setattr(checks.metadata, "distribution", lambda _: dist)
    return record


def test_station_cli_blind_comparison_and_ignored_bytecode(wheel, capsys, tmp_path):
    assert readiness.main(["station"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert first["installation_status"] == "RECORD_MATCHES"
    assert first["verified_entries"] == len(checks.REQUIRED)
    assert not first["deployment_allowed"]
    cache = tmp_path / "factoryvision/__pycache__"
    cache.mkdir()
    (cache / "check.pyc").write_bytes(b"cache")
    lines = wheel.read_text().splitlines() + ["factoryvision/__pycache__/check.pyc,,"]
    wheel.write_text("\n".join(reversed(lines)))
    assert readiness.main(["station", "--expected", first["baseline_id"]]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["installation_status"] == "BASELINE_MATCHES"
    assert not result["deployment_allowed"]
    assert readiness.main(["station", "--expected", "0" * 64]) == 2
    assert json.loads(capsys.readouterr().out)["installation_status"] == "BASELINE_MISMATCH"


@pytest.mark.parametrize(
    "damage",
    [
        "extra",
        "deleted",
        "tamper",
        "size",
        "missing_record",
        "too_big",
        "corrupt",
        "missing_line",
        "duplicate",
        "case",
    ],
)
def test_damage_refuses_baseline(wheel, tmp_path, damage):
    module = tmp_path / "factoryvision/readiness.py"
    if damage == "extra":
        (module.parent / "private.py").write_bytes(b"x")
    elif damage == "deleted":
        module.unlink()
    elif damage == "tamper":
        module.write_bytes(b"x" * module.stat().st_size)
    elif damage == "size":
        module.write_bytes(b"")
    elif damage == "missing_record":
        wheel.unlink()
    elif damage == "too_big":
        wheel.write_bytes(b"a" * (checks.MAX_RECORD + 1))
    elif damage == "corrupt":
        wheel.write_bytes(b"\xff")
    elif damage == "missing_line":
        wheel.write_text("\n".join(wheel.read_text().splitlines()[1:]))
    else:
        line = wheel.read_text().splitlines()[0]
        suffix = line if damage == "duplicate" else line.upper()
        wheel.write_text(wheel.read_text() + "\n" + suffix)
    result = checks.report()
    assert result["installation_status"] == "RECORD_UNAVAILABLE_OR_INVALID"
    assert result["baseline_id"] is None
    assert str(tmp_path) not in json.dumps(result)


@pytest.mark.parametrize("suffix", ["../private.py", "x:private", "NUL", "a\\private", "/private"])
def test_reject_unsafe_record_before_reading(wheel, suffix):
    wheel.write_text("factoryvision/" + suffix + ",sha256=x,1\n" + wheel.read_text())
    assert checks.report()["installation_status"] == "RECORD_UNAVAILABLE_OR_INVALID"


@pytest.mark.parametrize("name", ["RECORD", checks.DIST, "factoryvision", "readiness.py"])
def test_redirected_metadata_or_installation_refused(wheel, monkeypatch, name):
    original = Path.lstat

    def fake_link(self):
        if self.name == name:
            return SimpleNamespace(
                st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
            )
        return original(self)

    monkeypatch.setattr(Path, "lstat", fake_link)
    assert checks.report()["installation_status"] == "RECORD_UNAVAILABLE_OR_INVALID"


def test_unexpected_runtime_and_dependency_values_are_not_echoed(wheel, monkeypatch):
    def lookup(name):
        if name == "pillow":
            raise checks.metadata.PackageNotFoundError(name)
        return "private" if name == "torch" else checks.PROFILE[name]

    monkeypatch.setattr(checks.metadata, "version", lookup)
    monkeypatch.setattr(checks.sysconfig, "get_platform", lambda: "other")
    result = checks.report()
    assert result["installation_status"] == "PROFILE_MISMATCH"
    assert not result["runtime_matches"]
    assert result["package_version_mismatches"] == ["torch", "pillow"]
    assert "private" not in json.dumps(result)
