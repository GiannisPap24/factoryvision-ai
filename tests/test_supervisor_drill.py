"""Fictional 6B cases only. The new process receives no expected state."""

import json
import sqlite3
import tempfile
from contextlib import closing

import pytest

from factoryvision import maintenance
from factoryvision import supervisor_drill as drill
from factoryvision.domain.handoff_simulation import Step


def test_supervisor_exits_with_no_replay(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert maintenance.main(["supervisor"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["source"] == "synthetic" and not report["supervisor_retained"]
    assert not any(
        report[k]
        for k in (
            "equipment_connected",
            "inference_executed",
            "deployment_allowed",
            "automatic_resume",
        )
    )
    assert [r["outcome"] for r in report["scenarios"]] == [
        "manual_no_commit",
        "receipt_mismatch_hold",
        "manual_reconciliation",
        "receipt_mismatch_hold",
        "manual_completed",
    ]
    assert [r["committed_requests"] for r in report["scenarios"]] == [0, 1, 1, 1, 1]
    assert all(r["replayed_requests"] == 0 for r in report["scenarios"])
    assert not list(tmp_path.iterdir())


def pending(root):
    log = drill._Journal(root / drill._JOURNAL)
    for step, _ in drill._START:
        log.record(step)
    return log


@pytest.mark.parametrize("receipt", [None, b"", b"x" * 31, b"x" * 33, b"x" * 32])
def test_bad_checkpoint_never_recovers_from_a_staged_receipt(tmp_path, receipt):
    log = pending(tmp_path)
    if receipt is not None:
        (tmp_path / drill._HEAD).write_bytes(receipt)
    drill._publish(tmp_path, log.head, interrupt=True)
    before = log.path.read_bytes()
    result = drill._inspect(tmp_path)
    assert result == (
        "receipt_mismatch_hold" if receipt == b"x" * 32 else "checkpoint_unavailable_hold"
    )
    assert before == log.path.read_bytes()


def test_extra_event_even_with_matching_receipt_is_unknown(tmp_path):
    log = pending(tmp_path)
    log.record(Step("disconnect"))
    drill._publish(tmp_path, log.head)
    assert drill._inspect(tmp_path) == "receipt_mismatch_hold"


def test_recovery_refuses_a_changed_journal(tmp_path):
    log = pending(tmp_path)
    drill._publish(tmp_path, log.head)
    assert drill._inspect(tmp_path) == "manual_reconciliation"
    with closing(sqlite3.connect(log.path)) as db:
        db.execute("UPDATE simulation SET number=9 WHERE position=4")
        db.commit()
    assert drill._inspect(tmp_path) == "receipt_mismatch_hold"
    with pytest.raises(ValueError):
        drill._evidence(tmp_path, 4, 4)


def test_refuse_nonempty_root_and_unknown_task(tmp_path):
    root = tmp_path / "fv-supervisor-not-empty"
    root.mkdir()
    target = root / drill._HEAD
    target.write_bytes(b"keep")
    for task in ["request_pending", "unknown"]:
        with pytest.raises(ValueError):
            drill._run(root, task, drill._EXIT)
    assert target.read_bytes() == b"keep" and list(root.iterdir()) == [target]


def test_timeout_or_wrong_exit_cannot_count_as_success(tmp_path, monkeypatch, capsys):
    def timeout(*args, **kwargs):
        raise drill.subprocess.TimeoutExpired("private context", 10)

    def wrong(*args, **kwargs):
        return drill.subprocess.CompletedProcess([], 0, b"", b"")

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    for runner in (timeout, wrong):
        monkeypatch.setattr(drill.subprocess, "run", runner)
        assert maintenance.main(["supervisor"]) == 2
        assert json.loads(capsys.readouterr().out) == {
            "error": "CHECK_UNAVAILABLE",
            "deployment_allowed": False,
        }
        assert not list(tmp_path.iterdir())


def test_wrong_boundary_is_not_counted_as_an_expected_hold(tmp_path, monkeypatch):
    root = tmp_path / "fv-supervisor-wrong"
    root.mkdir()
    start = drill._run

    def substitute(root, task, code):
        return start(root, "reply_unsealed" if task == "request_unsealed" else task, code)

    monkeypatch.setattr(drill, "_run", substitute)
    with pytest.raises(ValueError):
        drill._case(root, "request_unsealed")


def test_even_a_matching_journal_cannot_clear_a_staged_change(tmp_path):
    log = pending(tmp_path)
    drill._publish(tmp_path, log.head)
    drill._publish(tmp_path, b"x" * 32, interrupt=True)
    assert drill._inspect(tmp_path) == "receipt_mismatch_hold"
