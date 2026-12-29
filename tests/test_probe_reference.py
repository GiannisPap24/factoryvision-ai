"""Only fabricated workspaces and independently retained copies of synthetic history."""

import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from test_probe_verify import _measure, _open, _snapshot
from test_probe_verify import journal as journal
from test_probe_verify import site as site

from factoryvision import probe_api
from factoryvision import probe_audit as cli
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store


@pytest.fixture
def copy_path(site, monkeypatch):
    folder = Path.cwd().parent / "retained"
    folder.mkdir()
    monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(folder))
    monkeypatch.setattr(sys, "argv", ["probe_audit", "compare"])
    return folder / audit.FILENAME


@pytest.fixture
def retained(journal, copy_path):
    with _open(journal) as log:
        _measure(log)
    copy_path.write_bytes((journal[2].audit_dir / audit.FILENAME).read_bytes())
    return copy_path


def _compare(capsys, code=0, reason=None):
    before = _snapshot(), store._observed.copy()
    assert cli.main() == code
    out = capsys.readouterr()
    assert not out.err and str(Path.cwd().parent) not in out.out
    assert before == (_snapshot(), store._observed)
    data = json.loads(out.out)
    assert data["schema"] == "synthetic-probe-comparison-v1"
    assert data["source"] == "synthetic"
    assert data["inference_executed"] is data["retry_authorized"] is False
    assert data["workspace_verified"] is (code != 2)
    assert data["status"] == {0: "consistent", 2: "unverified", 3: "unresolved"}[code]
    if code == 2:
        assert data["reason"] == reason
        assert set(data) == {
            "schema",
            "source",
            "inference_executed",
            "retry_authorized",
            "workspace_verified",
            "status",
            "reason",
        }
    return data


def test_exact_and_extended_without_writes_or_worker(journal, retained, capsys, monkeypatch):
    exact = _compare(capsys)
    assert exact["comparison"] == "exact"
    assert exact["reference_event_count"] == exact["event_count"] == 3
    with _open(journal) as log:
        _measure(log, 2)
    denied = Mock(side_effect=AssertionError)
    monkeypatch.setattr(store, "_exclusive", denied)
    monkeypatch.setattr(audit, "writer", denied)
    monkeypatch.setattr(probe_api, "serve", denied)
    monkeypatch.setattr(client, "CheckRun", denied)
    later = _compare(capsys)
    assert later["comparison"] == "extended"
    assert later["reference_event_count"] == 3 and later["event_count"] == 6
    assert later["slot_count"] == 2 and later["last_event"]["slot"] == 2
    assert all(
        value not in json.dumps(later)
        for value in (journal[1], "96.125", "44.625", "digest", "Bearer")
    )
    assert later == _compare(capsys)
    denied.assert_not_called()


def _fresh(action, expected):
    before = _snapshot()
    p = subprocess.run(
        [sys.executable, "-B", "-I", "-m", "factoryvision.probe_audit", action],
        capture_output=True,
        timeout=20,
    )
    assert p.returncode == expected and not p.stderr and before == _snapshot()
    return json.loads(p.stdout)


def test_all_live_copies_roll_back_together_after_restart(journal, copy_path):
    with _open(journal) as log:
        _measure(log)
    saved = _snapshot()
    with _open(journal) as log:
        _measure(log, 2)
    copy_path.write_bytes((journal[2].audit_dir / audit.FILENAME).read_bytes())
    assert _fresh("compare", 0)["reference_event_count"] == 6
    for path, (_, _, data) in saved.items():
        if data is not None:
            path.write_bytes(data)
    local = _fresh("verify", 0)
    assert local["event_count"] == 3 and local["schema"] == "synthetic-probe-verification-v1"
    result = _fresh("compare", 2)
    assert result["reason"] == "reference_mismatch"
    assert "event_count" not in result and not result["retry_authorized"]


def test_reserved_or_interrupted_copy_never_resolves_work(journal, copy_path, capsys):
    live = journal[2].audit_dir / audit.FILENAME
    with _open(journal) as log:
        log.save(store.Record(1, "dim"))
    copy_path.write_bytes(live.read_bytes())
    assert _compare(capsys, 3)["comparison"] == "exact"
    with _open(journal) as log:
        log.save(store.Record(1, "dim", "interrupted"))
    result = _compare(capsys, 3)
    assert result["comparison"] == "extended" and result["reference_event_count"] == 1
    assert result["last_event"]["intended_state"] == "interrupted"


@pytest.mark.parametrize("change", ["binding", "first", "last", "unrelated"])
def test_any_changed_byte_prevents_a_match(journal, retained, change, capsys):
    data = bytearray(retained.read_bytes())
    if change == "unrelated":
        data[audit._HEADER :] = b"x" * (len(data) - audit._HEADER)
    else:
        at = {"binding": 12, "first": audit._HEADER + audit._SIZE + 8, "last": -1}[change]
        data[at] ^= 1
    retained.write_bytes(data)
    _compare(capsys, 2, "reference_mismatch")


@pytest.mark.parametrize("part", ["empty", "magic", "header", "bound", "partial", "extra", "large"])
def test_incomplete_or_oversized_copy_is_unavailable(retained, part, capsys):
    raw = retained.read_bytes()
    retained.write_bytes(
        {
            "empty": b"",
            "magic": b"bad!" + raw[4:],
            "header": raw[: audit._HEADER],
            "bound": raw[: audit._HEADER + audit._SIZE],
            "partial": raw[:-1],
            "extra": raw + b"x",
            "large": raw.ljust(audit._LIMIT + 1, b"x"),
        }[part]
    )
    _compare(capsys, 2, "reference_unavailable")


@pytest.mark.parametrize(
    "case",
    ["missing", "unset", "relative", "live", "nested", "profile", "work", "hardlink", "directory"],
)
def test_wrong_copy_location_is_never_used(journal, retained, case, monkeypatch, capsys):
    env = audit.REFERENCE_ENVIRONMENT
    live = journal[2].audit_dir
    if case == "unset":
        monkeypatch.delenv(env)
    elif case == "relative":
        monkeypatch.setenv(env, os.path.relpath(retained.parent))
    elif case == "live":
        monkeypatch.setenv(env, str(live))
    elif case in ("nested", "work", "profile"):
        root = {"nested": live, "work": Path.cwd(), "profile": Path(os.environ["USERPROFILE"])}[
            case
        ]
        folder = root / "second"
        folder.mkdir()
        (folder / audit.FILENAME).write_bytes(retained.read_bytes())
        monkeypatch.setenv(env, str(folder))
    else:
        moved = retained.rename(retained.with_name("original"))
        if case == "hardlink":
            retained.hardlink_to(moved)
        elif case == "directory":
            retained.mkdir()
    _compare(capsys, 2, "reference_unavailable")


def test_no_fallback_to_an_unbound_or_missing_live_log(site, copy_path, monkeypatch, capsys):
    work, external = site
    audit.prepare(external, work)
    _compare(capsys, 2, "evidence_unavailable")
    monkeypatch.delenv(audit.ENVIRONMENT)
    _compare(capsys, 2, "audit_unavailable")


def test_validate_live_files_first(journal, retained, monkeypatch, capsys):
    denied = Mock(side_effect=AssertionError)
    monkeypatch.setattr(audit, "compare_reference", denied)
    with _open(journal):
        _compare(capsys, 2, "busy")
    journal[2].profile.write_bytes(b"damaged")
    _compare(capsys, 2, "evidence_unavailable")
    denied.assert_not_called()


def test_maximum_live_and_saved_event_count(journal, copy_path, capsys):
    with _open(journal) as log:
        for i in range(1, 65):
            for state in ("reserved", "dispatched", "cancelling", "cancelled"):
                log.save(store.Record(i, "dim", state, int(state != "reserved")))
    copy_path.write_bytes((journal[2].audit_dir / audit.FILENAME).read_bytes())
    assert copy_path.stat().st_size == audit._LIMIT
    result = _compare(capsys)
    assert result["comparison"] == "exact" and result["reference_event_count"] == 256
