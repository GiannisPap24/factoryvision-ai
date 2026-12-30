"""Worker exits are confined to disposable synthetic journals."""

import json
import tempfile

import pytest

from factoryvision import handoff_restart as restart
from factoryvision import maintenance
from factoryvision.domain.handoff_simulation import Step


def test_worker_termination_in_all_three_phases(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    assert maintenance.main(["restart"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert not list(tmp_path.iterdir())
    assert report["source"] == "synthetic" and report["supervisor_retained"]
    assert not any(
        report[key] for key in ("deployment_allowed", "inference_executed", "equipment_connected")
    )
    assert [row["outcome"] for row in report["scenarios"]] == [
        "manual_no_commit",
        "receipt_mismatch_hold",
        "manual_reconciliation",
    ]
    assert all(row["replayed_requests"] == 0 for row in report["scenarios"])


@pytest.mark.parametrize("event", [None, Step("disconnect")])
def test_no_false_pass_on_wrong_or_missing_commit(tmp_path, monkeypatch, event):
    def fake(root, when):
        log = restart._Journal(root / "handoff.db")
        for step, _ in restart._START[:-1]:
            log.record(step)
        receipt = log.head
        if event:
            log.record(event)
        log.head = receipt
        return log

    monkeypatch.setattr(restart, "_interrupt", fake)
    with pytest.raises(ValueError):
        restart._case(tmp_path, "before_receipt")


def test_worker_ignores_host_entry_point(tmp_path, monkeypatch):
    import __main__

    monkeypatch.setattr(__main__, "__file__", str(tmp_path / "gone.py"), raising=False)
    root = tmp_path / "fv-handoff-test"
    root.mkdir()
    assert restart._case(root, "after_receipt")["outcome"] == "manual_reconciliation"


def test_invalid_worker_output_and_timeout(monkeypatch, tmp_path):
    def incomplete(*args, **kwargs):
        return restart.subprocess.CompletedProcess([], 73, b"", b"")

    def timeout(*args, **kwargs):
        raise restart.subprocess.TimeoutExpired("synthetic", 20)

    for runner in (incomplete, timeout):
        monkeypatch.setattr(restart.subprocess, "run", runner)
        with pytest.raises(ValueError):
            restart._interrupt(tmp_path, "before_commit")


def test_sender_rejects_nonempty_directory(tmp_path):
    root = tmp_path / "fv-handoff-existing"
    root.mkdir()
    sentinel = root / "handoff.db"
    sentinel.write_bytes(b"untouched")
    with pytest.raises(ValueError):
        restart._interrupt(root, "before_commit")
    assert sentinel.read_bytes() == b"untouched"


@pytest.mark.parametrize("when", ["before_commit", "before_receipt", "after_receipt"])
def test_corrupt_startup_receipt_is_not_an_expected_discrepancy(monkeypatch, tmp_path, when):
    run = restart.subprocess.run

    def corrupt(*args, **kwargs):
        worker = run(*args, **kwargs)
        assert worker.returncode == 73 and len(worker.stdout) in (32, 64)
        worker.stdout = bytes([worker.stdout[0] ^ 1]) + worker.stdout[1:]
        return worker

    monkeypatch.setattr(restart.subprocess, "run", corrupt)
    root = tmp_path / "fv-handoff-receipt"
    root.mkdir()
    with pytest.raises(ValueError):
        restart._case(root, when)
