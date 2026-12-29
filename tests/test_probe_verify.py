"""Cross-check only fabricated synthetic logs. No repair, enrollment, worker or API."""

import json
import sqlite3
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from factoryvision import probe_audit as cli
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client
from factoryvision.inference import probe_store as store


@pytest.fixture
def site(tmp_path, monkeypatch):
    work, profile, external = (tmp_path / name for name in ("work", "profile", "external"))
    for directory in work, profile, external:
        directory.mkdir()
    monkeypatch.setattr(store, "_observed", {})
    monkeypatch.chdir(work)
    monkeypatch.setenv("USERPROFILE", str(profile))
    monkeypatch.setenv("LOCALAPPDATA", str(profile))
    monkeypatch.setenv(audit.ENVIRONMENT, str(external))
    monkeypatch.setattr(sys, "argv", ["probe_audit", "verify"])
    return work, external


@pytest.fixture
def journal(site):
    work, directory = site
    audit.prepare(directory, work)
    return client._journal(work, None, create=True, audit_dir=directory)


def _snapshot():
    # Include file identities and write times. Identical rewritten bytes also count.
    return {
        p: (p.stat().st_ino, p.stat().st_mtime_ns, p.read_bytes() if p.is_file() else None)
        for p in Path.cwd().parent.rglob("*")
    }


def _verify(capsys, code, reason=None):
    before = _snapshot()
    seen = store._observed.copy()
    assert cli.main() == code
    captured = capsys.readouterr()
    assert not captured.err and str(Path.cwd().parent) not in captured.out
    assert _snapshot() == before and store._observed == seen
    result = json.loads(captured.out)
    assert result["workspace_verified"] is (code != 2)
    assert result["retry_authorized"] is result["inference_executed"] is False
    assert result["source"] == "synthetic"
    assert result["schema"] == "synthetic-probe-verification-v1"
    assert result["status"] == {0: "consistent", 2: "unverified", 3: "unresolved"}[code]
    if code == 2:
        assert set(result) == {
            "source",
            "schema",
            "retry_authorized",
            "inference_executed",
            "workspace_verified",
            "status",
            "reason",
        }
        if reason:
            assert result["reason"] == reason
    return result


def _open(journal):
    path, identity, seals = journal
    return store.open_store(path, identity, checkpoint=seals)


def _measure(log, slot=1):
    log.save(store.Record(slot, "dim"))
    log.save(store.Record(slot, "dim", "dispatched", 1))
    log.save(store.Record(slot, "dim", "succeeded", 1, 96.125, 44.625))


def test_unprepared_unbound_or_missing_configuration_never_provisions(site, monkeypatch, capsys):
    work, directory = site
    _verify(capsys, 2, "audit_unavailable")
    audit.prepare(directory, work)
    _verify(capsys, 2)
    monkeypatch.delenv(audit.ENVIRONMENT)
    _verify(capsys, 2, "audit_unavailable")
    assert not list(work.iterdir()) and not audit.inspect_log(directory)["bound"]


def test_non_enrolled_log_cannot_be_adopted(site, capsys):
    work, directory = site
    client._journal(work, None, create=True)
    audit.prepare(directory, work)
    _verify(capsys, 2, "audit_unavailable")
    assert not audit.inspect_log(directory)["bound"]


def test_empty_binding_and_repeated_terminal_slots_are_read_only(journal, capsys, monkeypatch):
    empty = _verify(capsys, 0)
    assert empty["slot_count"] == empty["event_count"] == 0 and empty["last_event"] is None
    with _open(journal) as log:
        _measure(log)
        _measure(log, 2)
    monkeypatch.setattr(store, "_observed", {})
    denied = Mock(side_effect=AssertionError)
    monkeypatch.setattr(store, "_exclusive", denied)
    monkeypatch.setattr(audit, "writer", denied)
    monkeypatch.setattr(client, "CheckRun", denied)
    trace = []
    connect = sqlite3.connect

    def readonly(url, **kwargs):
        assert url.endswith("?mode=ro") and kwargs == {"uri": True, "timeout": 0}
        db = connect(url, **kwargs)
        db.set_trace_callback(trace.append)
        return db

    monkeypatch.setattr(sqlite3, "connect", readonly)
    result = _verify(capsys, 0)
    assert result == _verify(capsys, 0)
    assert result["slot_count"] == 2 and result["event_count"] == 6
    assert result["last_event"] == {
        "sequence": 6,
        "condition": "dim",
        "slot": 2,
        "intended_state": "succeeded",
        "dispatch_possible": True,
    }
    assert trace and all(q.startswith(("PRAGMA", "SELECT", "BEGIN")) for q in trace)
    denied.assert_not_called()
    for private in (journal[1], "96.125", "44.625", "luma", "contrast", "Bearer"):
        assert private not in json.dumps(result)


@pytest.mark.parametrize(
    "state,charged",
    [
        ("reserved", 0),
        ("dispatched", 1),
        ("cancelling", 0),
        ("cancelling", 1),
        ("unknown", 1),
        ("interrupted", 0),
        ("interrupted", 1),
        ("failed", 0),
        ("cancelled", 1),
        ("timed_out", 1),
    ],
)
def test_consistency_does_not_certify_an_outcome(journal, state, charged, capsys):
    with _open(journal) as log:
        log.save(store.Record(1, "bright"))
        if charged:
            log.save(store.Record(1, "bright", "dispatched", 1))
        if state not in ("reserved", "dispatched"):
            log.save(store.Record(1, "bright", state, charged))
    code = 3 if state in store.ACTIVE + store.UNCERTAIN else 0
    last = _verify(capsys, code)["last_event"]
    assert last["intended_state"] == state and last["dispatch_possible"] is bool(charged)


@pytest.mark.parametrize("suffix", ["-wal", "-shm", "-journal"])
def test_sidecar_blocks_before_sqlite_opens(journal, suffix, capsys, monkeypatch):
    path = journal[0]
    path.with_name(path.name + suffix).write_bytes(b"preserve")
    denied = Mock(side_effect=AssertionError)
    monkeypatch.setattr(sqlite3, "connect", denied)
    _verify(capsys, 2, "sidecar_present")
    denied.assert_not_called()


@pytest.mark.parametrize("damage", ["wal_header", "size", "truncated"])
def test_refuse_unexpected_database_without_side_effects(journal, damage, capsys, monkeypatch):
    path = journal[0]
    raw = path.read_bytes()
    path.write_bytes(
        {
            "wal_header": raw[:18] + b"\x02\x02" + raw[20:],
            "size": raw.ljust(1024 * 1024 + 1, b"x"),
            "truncated": raw[:8],
        }[damage]
    )
    denied = Mock(side_effect=AssertionError)
    monkeypatch.setattr(sqlite3, "connect", denied)
    _verify(capsys, 2)
    denied.assert_not_called()


def test_exclusive_owner_blocks_without_recovery(journal, capsys):
    with _open(journal):
        _verify(capsys, 2, "busy")
    _verify(capsys, 0)


@pytest.mark.parametrize("source", ["guard", "workspace", "profile", "external", "db", "marker"])
def test_missing_or_changed_local_evidence_returns_no_partial_report(journal, source, capsys):
    path, _, seals = journal
    with _open(journal) as log:
        _measure(log)
    if source == "db":
        # Close the connection before independently checking the altered record.
        db = sqlite3.connect(path)
        try:
            db.execute("UPDATE requests SET luma=98.5")
            db.commit()
        finally:
            db.close()
    else:
        source_path = {
            "workspace": seals.workspace,
            "profile": seals.profile,
            "external": seals.audit_dir / audit.FILENAME,
            "guard": path.with_name(path.name + "-guard"),
            "marker": path.parent / "owner.id",
        }[source]
        source_path.rename(source_path.with_name("preserved"))
    _verify(capsys, 2)


def test_wrong_intermediate_state_detected_even_when_final_digest_matches(
    journal, capsys, monkeypatch
):
    # Simulate a faulty writer supplying a bad reservation digest, followed by
    # a real terminal commit. The external log alone still has a valid structure.
    append = audit._Writer.append

    def bad_reservation(writer, digest, record):
        return append(writer, bytes(32) if record.state == "reserved" else digest, record)

    monkeypatch.setattr(audit._Writer, "append", bad_reservation)
    with _open(journal) as log:
        log.save(store.Record(1, "dim"))
        log.save(store.Record(1, "dim", "failed"))
    assert audit.inspect_log(journal[2].audit_dir)["event_count"] == 2
    _verify(capsys, 2)


def test_partial_flush_is_never_an_outcome(journal, capsys, monkeypatch):
    seal = store._seal

    def stop_after_receipt(file, head):
        seal(file, head)
        raise OSError("private")

    with _open(journal) as log:
        log.save(store.Record(1, "dim"))
        monkeypatch.setattr(store, "_seal", stop_after_receipt)
        with pytest.raises(OSError):
            log.save(store.Record(1, "dim", "dispatched", 1))
    assert audit.inspect_log(journal[2].audit_dir)["events"][-1]["dispatch_possible"]
    _verify(capsys, 2, "evidence_unavailable")


@pytest.mark.parametrize("part", ["local", "external", "all"])
def test_rollback_of_observed_history_cannot_be_verified(journal, part, capsys, monkeypatch):
    with _open(journal) as log:
        _measure(log)
    saved = _snapshot()
    with _open(journal) as log:
        _measure(log, 2)
    for path, (_, _, data) in saved.items():
        external = path.parent == journal[2].audit_dir
        if data is not None and (part == "all" or (part == "external") == external):
            path.write_bytes(data)
    if part != "all":
        # A fresh process still has at least one later disk copy.
        monkeypatch.setattr(store, "_observed", {})
    _verify(capsys, 2)


def test_native_error_text_does_not_cross_cli(journal, capsys, monkeypatch):
    def fail(*args, **kwargs):
        raise sqlite3.OperationalError("private arbitrary detail")

    monkeypatch.setattr(sqlite3, "connect", fail)
    _verify(capsys, 2, "evidence_unavailable")


def test_full_capacity_and_reopen_in_fresh_process(journal):
    with _open(journal) as log:
        for slot in range(1, 65):
            log.save(store.Record(slot, "dim"))
            log.save(store.Record(slot, "dim", "dispatched", 1))
            log.save(store.Record(slot, "dim", "cancelling", 1))
            log.save(store.Record(slot, "dim", "cancelled", 1))
    before = _snapshot()
    child = subprocess.run(
        [sys.executable, "-B", "-I", "-m", "factoryvision.probe_audit", "verify"],
        check=True,
        capture_output=True,
        timeout=20,
    )
    result = json.loads(child.stdout)
    assert not child.stderr and result["status"] == "consistent"
    assert result["event_count"] == 256 and result["slot_count"] == 64
    assert result["last_event"]["intended_state"] == "cancelled"
    assert _snapshot() == before
