"""Synthetic dependency graphs and private handoff checks."""

import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from scripts import accessibility, milestone, release_sbom

PROJECT = {"name": "factoryvision-ai", "version": "0.1.0"}
NOTICES = {"example": {"version": "2.0+cpu"}, "nested": {"version": "1.1"}}


@pytest.fixture
def graph():
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "metadata": {"component": {"type": "library", "bom-ref": "root", **PROJECT}},
        "components": [
            {
                "type": "library",
                "bom-ref": name,
                "name": name,
                "version": item["version"],
                "externalReferences": [{"url": "file:///private-example"}],
            }
            for name, item in NOTICES.items()
        ],
        "dependencies": [
            {"ref": "root", "dependsOn": ["example"]},
            {"ref": "example", "dependsOn": ["nested"]},
            {"ref": "nested"},
        ],
    }


def test_minimal_graph_and_no_private_metadata(graph):
    result = release_sbom.inventory(graph, PROJECT, NOTICES)
    assert "private-example" not in json.dumps(result)
    assert result["components"][0]["purl"] == "pkg:pypi/example@2.0%2Bcpu"
    assert result["dependencies"][0]["dependsOn"] == ["nested@1.1"]
    assert result["metadata"]["component"]["bom-ref"] == "factoryvision-ai@0.1.0"
    graph["components"].reverse()
    graph["dependencies"].reverse()
    assert release_sbom.inventory(graph, PROJECT, NOTICES) == result


@pytest.mark.parametrize(
    "damage",
    [
        "version",
        "extra",
        "name",
        "ref",
        "missing",
        "unknown",
        "edge",
        "orphan",
        "duplicate",
        "root",
        "format",
        "profile",
        "private",
    ],
)
def test_inconsistent_sbom_stops_release(graph, damage):
    first, second = graph["components"]
    dependencies = graph["dependencies"]
    if damage == "version":
        first["version"] = "2.0"
    elif damage == "extra":
        graph["components"].append({**first, "name": "unexpected", "bom-ref": "extra"})
    elif damage == "name":
        graph["components"].append({**first, "bom-ref": "duplicate"})
    elif damage == "ref":
        second["bom-ref"] = first["bom-ref"]
    elif damage == "missing":
        graph["components"].pop()
    elif damage == "unknown":
        dependencies[0]["dependsOn"] = ["absent"]
    elif damage == "edge":
        dependencies.pop()
    elif damage == "orphan":
        dependencies[1]["dependsOn"] = []
    elif damage == "duplicate":
        dependencies.append(dependencies[1])
    elif damage == "root":
        graph["metadata"]["component"]["name"] = "other-project"
    elif damage == "format":
        graph["specVersion"] = "other"
    elif damage == "profile":
        first["type"] = "application"
    elif damage == "private":
        first["version"] = "file:///private-example"
    with pytest.raises((ValueError, KeyError)):
        release_sbom.inventory(graph, PROJECT, NOTICES)


def test_focused_report_per_run(tmp_path, monkeypatch):
    monkeypatch.setattr(milestone, "__file__", str(tmp_path / "scripts/milestone.py"))
    monkeypatch.setenv("FV_MILESTONE", "private/path")
    reporter = SimpleNamespace(stats={"passed": [object()], "skipped": ["private detail"]})
    config = SimpleNamespace(
        pluginmanager=SimpleNamespace(getplugin=lambda key: reporter),
        option=SimpleNamespace(collectonly=False),
    )
    session = SimpleNamespace(config=config)
    milestone.pytest_sessionstart(session)
    first = session.fv_checkpoint.file
    assert "INCOMPLETE" in first.read_text(encoding="utf-8")
    session.exitstatus = 0
    milestone.finish_focused(session)
    text = first.read_text(encoding="utf-8")
    assert "private" not in text and "1 passed, 1 skipped" in text
    assert "Focused pytest · PASS" in text and "Full offline CI" not in text
    monkeypatch.setenv("FV_MILESTONE", "V3.3")
    milestone.pytest_sessionstart(session)
    session.exitstatus = 1
    milestone.finish_focused(session)
    other = session.fv_checkpoint.file.read_text(encoding="utf-8")
    assert "V3.3" in other and "FAILED" in other
    assert first.read_text(encoding="utf-8") == text
    session.exitstatus = 0
    reporter.stats.pop("passed")
    milestone.pytest_sessionstart(session)
    milestone.finish_focused(session)
    assert "INCOMPLETE" in session.fv_checkpoint.file.read_text(encoding="utf-8")


def test_corrupt_summary_cannot_establish_success(tmp_path):
    report = milestone.Checkpoint(tmp_path)
    (report.folder / "tests.xml").write_text(
        '<testsuites><testsuite tests="4" skipped="5" failures="0" errors="0"/></testsuites>',
        encoding="utf-8",
    )
    with pytest.raises(ValueError):
        report.tests()
    assert "INCOMPLETE" in report.file.read_text(encoding="utf-8")


def test_axe_launcher_is_loopback_only_and_temporary(tmp_path, monkeypatch):
    library = tmp_path / "engine.js"
    library.write_bytes(b"synthetic test")
    monkeypatch.setattr(accessibility, "ROOT", tmp_path)
    monkeypatch.setattr(accessibility, "AXE", library)
    calls = []

    def preview(command, *, cwd, env, check):
        calls.append(Path(cwd))
        assert check and Path(cwd).parent == tmp_path / ".tmp"
        assert not list(Path(cwd).iterdir())
        assert env["FV_AXE_SESSION"] == Path(cwd).name
        for flag in (
            "--server.address=127.0.0.1",
            "--server.port=8564",
            "--server.enableCORS=true",
            "--server.enableXsrfProtection=true",
            "--server.enableStaticServing=false",
            "--browser.gatherUsageStats=false",
        ):
            assert flag in command

    monkeypatch.setattr(accessibility.subprocess, "run", preview)
    with pytest.raises(ValueError, match="axe-core"):
        accessibility.launch(8564)
    monkeypatch.setattr(accessibility, "DIGEST", hashlib.sha256(library.read_bytes()).hexdigest())
    with pytest.raises(ValueError, match="port"):
        accessibility.launch(0)
    assert not calls
    accessibility.launch(8564)
    assert len(calls) == 1 and not calls[0].exists()


def test_source_checkout_state(tmp_path, monkeypatch):
    assert milestone.revision(tmp_path) == "unavailable"
    (tmp_path / ".git").mkdir()
    values = iter((b"1" * 40, b"?? private", b"non-commit", b""))
    monkeypatch.setattr(milestone.subprocess, "check_output", lambda *a, **k: next(values))
    assert milestone.revision(tmp_path) == "1" * 40 + " with local edits"
    assert milestone.revision(tmp_path) == "unavailable"


def test_brief_windows_sharing_conflict_and_persistent_denial(tmp_path, monkeypatch):
    report = milestone.Checkpoint(tmp_path)
    original = Path.replace
    attempts = []

    def interrupted(source, target):
        attempts.append(target)
        if len(attempts) <= 2:
            raise PermissionError
        return original(source, target)

    monkeypatch.setattr(milestone.time, "sleep", lambda delay: None)
    monkeypatch.setattr(Path, "replace", interrupted)
    report.advance("Validation")
    assert len(attempts) == 3 and "Validation" in report.file.read_text(encoding="utf-8")

    def denied(source, target):
        raise PermissionError

    monkeypatch.setattr(Path, "replace", denied)
    with pytest.raises(PermissionError):
        report.finish(True)
    assert "PASS" not in report.file.read_text(encoding="utf-8")
