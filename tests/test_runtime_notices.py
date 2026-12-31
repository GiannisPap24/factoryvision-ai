"""Compare only metadata of the pinned Windows application runtime."""

import json
import tomllib
from pathlib import Path

import pytest

from factoryvision import maintenance, station_check
from factoryvision import runtime_notices as notices


def test_profile_uses_locked_windows_versions():
    locked = tomllib.loads((Path(__file__).parents[1] / "uv.lock").read_text(encoding="utf-8"))
    pairs = {(pkg["name"], pkg["version"]) for pkg in locked["package"]}
    profile = notices._reference()
    assert len(profile) == 49
    assert profile["reportlab"]["version"] == "5.2.0"
    assert profile["reportlab"]["notices"] == 1
    assert sum(r["notices"] for r in profile.values()) == 166
    assert [k for k, v in profile.items() if not v["notices"]] == ["streamlit"]
    assert all((name, row["version"]) in pairs for name, row in profile.items())
    for name, pin in station_check.PROFILE.items():
        if name != "factoryvision-ai":
            assert profile[name]["version"] == pin


@pytest.fixture
def environment(tmp_path, monkeypatch):
    root = tmp_path / "private"
    root.mkdir()
    reference = {}
    for name in ("red-app", "blue"):
        folder = root / (name.replace("-", "_") + "-2.0+cpu.dist-info")
        folder.mkdir()
        (folder / "METADATA").write_bytes(b"private package metadata")
        if name == "red-app":
            (folder / "licenses").mkdir()
            (folder / "licenses" / "NOTICE").write_bytes(b"private notice")
            (folder / "AUTHORS").write_bytes(b"private names")
        count, digest = notices._fingerprint(folder)
        reference[name] = dict(version="2.0+cpu", notices=count, digest=digest)
    monkeypatch.setattr(notices, "_reference", lambda: reference)
    monkeypatch.setattr(notices.sysconfig, "get_path", lambda name: str(root))
    return root, root / "red_app-2.0+cpu.dist-info"


def test_report_is_minimal_and_never_licenses_a_release(environment, capsys):
    root, folder = environment
    (folder / "RECORD").write_bytes(b"private")
    (root / station_check.DIST).mkdir()
    assert maintenance.main(["notices"]) == 0
    text = capsys.readouterr().out
    assert "private" not in text and "digest" not in text and str(root) not in text
    report = json.loads(text)
    assert report["status"] == "INVENTORY_MATCH"
    assert report["matching_notices"] == 2 and report["without_notice"] == 1
    assert report["redistribution_review_required"]
    assert not report["dependency_code_verified"] and not report["deployment_allowed"]
    assert [x["status"] for x in report["components"]] == ["match", "no_notice"]


@pytest.mark.parametrize(
    "change,status",
    [
        ("removed", "missing"),
        ("duplicate", "ambiguous"),
        ("version", "version_mismatch"),
        ("text", "files_changed"),
        ("metadata", "files_changed"),
        ("rename", "files_changed"),
        ("additional", "files_changed"),
        ("oversize", "unavailable"),
        ("no_metadata", "unavailable"),
    ],
)
def test_runtime_drift(environment, change, status):
    root, folder = environment
    match change:
        case "removed":
            folder.rename(root / "missing")
        case "duplicate":
            (root / "red.app-4.dist-info").mkdir()
        case "version":
            folder.rename(root / "red_app-3.dist-info")
        case "text":
            (folder / "AUTHORS").write_bytes(b"different")
        case "metadata":
            (folder / "METADATA").write_bytes(b"different")
        case "rename":
            (folder / "AUTHORS").rename(folder / "COPYING")
        case "additional":
            (folder / "licenses" / "EXTRA").write_bytes(b"notice")
        case "oversize":
            (folder / "AUTHORS").write_bytes(b"x" * (1024**2 + 1))
        case "no_metadata":
            (folder / "METADATA").unlink()
    report = notices.report()
    assert report["status"] == "REVIEW_ENVIRONMENT" and report["discrepancies"] == 1
    assert report["components"][0]["status"] == status
    assert report["matching_notices"] == 0


def test_unlisted_distribution_is_counted_but_not_disclosed(environment, capsys):
    root, _ = environment
    (root / "sensitive-name-9.dist-info").mkdir()
    assert maintenance.main(["notices"]) == 2
    text = capsys.readouterr().out
    assert "sensitive" not in text and json.loads(text)["additional_distributions"] == 1


def test_refuse_redirected_notice_directories(environment, monkeypatch):
    _, folder = environment
    real = notices._plain

    def guard(entry):
        if entry == folder / "licenses":
            raise ValueError("private")
        return real(entry)

    monkeypatch.setattr(notices, "_plain", guard)
    assert notices.report()["components"][0]["status"] == "unavailable"


def test_reject_incomplete_profile(tmp_path, monkeypatch):
    path = tmp_path / "profile.json"
    path.write_text("{}")
    monkeypatch.setattr(notices, "_REFERENCE", path)
    with pytest.raises(ValueError):
        notices._reference()


@pytest.mark.parametrize("data", [b"x" * 65537, b"[]"], ids=["oversized", "modified"])
def test_profile_is_bounded_and_pinned(monkeypatch, tmp_path, data):
    path = tmp_path / "profile.json"
    path.write_bytes(data)
    monkeypatch.setattr(notices, "_REFERENCE", path)
    with pytest.raises(ValueError):
        notices._reference()


def test_reference_uses_checked_directory_and_member(monkeypatch):
    visits = []

    def refuse(path):
        visits.append(path)
        raise ValueError("redirect")

    monkeypatch.setattr(station_check, "_plain", refuse)
    with pytest.raises(ValueError):
        notices._reference()
    assert visits


def test_legacy_distribution_also_needs_review(environment):
    root, _ = environment
    (root / "legacy.egg-info").mkdir()
    result = notices.report()
    assert result["status"] == "REVIEW_ENVIRONMENT" and result["additional_distributions"] == 1
