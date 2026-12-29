"""Restart and concurrency checks using a fresh local journal and synthetic pixels only."""

import json
import os
import sqlite3
import stat
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event
from types import SimpleNamespace

import pytest

from factoryvision.cli import main
from factoryvision.inference import probe_journal as journal
from factoryvision.inference.capture_probe import CONDITIONS, measure_condition


def test_fixed_capture_conditions():
    values = {c: measure_condition(c) for c in CONDITIONS}
    mean, contrast = values["reference"]
    assert mean == 128
    assert values["dim"] == (96, contrast)
    assert values["bright"] == (160, contrast)
    for condition in ("defocus", "horizontal_motion"):
        assert abs(values[condition][0] - mean) < 0.1
        assert 0 < values[condition][1] < contrast
    with pytest.raises(ValueError):
        measure_condition("unsupported")


def test_duplicate_while_active_then_replay(tmp_path, monkeypatch):
    path = tmp_path / "journal.db"
    identity = journal.initialize(path)
    entered, finish = Event(), Event()
    calls = []

    def held(condition):
        calls.append(condition)
        entered.set()
        assert finish.wait(timeout=10)
        return 128, 22

    monkeypatch.setattr(journal, "measure_condition", held)
    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(journal.request, path, identity, 64, "reference")
        try:
            assert entered.wait(timeout=10)
            assert journal.request(path, identity, 64, "reference")["state"] == "unconfirmed"
            assert journal.request(path, identity, 64)["state"] == "unconfirmed"
            with pytest.raises(journal.JournalError, match="another condition"):
                journal.request(path, identity, 64, "dim")
        finally:
            finish.set()
        result = first.result(timeout=10)
    assert result == {
        "slot": 64,
        "state": "succeeded",
        "condition": "reference",
        "luma_mean": 128,
        "edge_contrast_rms": 22,
    }
    assert journal.request(path, identity, 64, "reference") == result
    assert calls == ["reference"]


@pytest.mark.parametrize("after_measurement", [False, True])
def test_process_death_leaves_unknown_execution_and_never_redispatches(
    tmp_path, monkeypatch, after_measurement
):
    path = tmp_path / "crash.db"
    identity = journal.initialize(path)
    child = """
import os, sys
from pathlib import Path
from factoryvision.inference import probe_journal as journal
measure = journal.measure_condition
def interrupted(condition):
    if sys.argv[3] == 'yes':
        measure(condition)
    os._exit(73)
journal.measure_condition = interrupted
journal.request(Path(sys.argv[1]), sys.argv[2], 1, 'reference')
"""
    proc = subprocess.run(
        [sys.executable, "-c", child, str(path), identity, "yes" if after_measurement else "no"],
        cwd=tmp_path,
        timeout=30,
        check=False,
    )
    assert proc.returncode == 73
    monkeypatch.setattr(journal, "measure_condition", lambda c: pytest.fail("unexpected replay"))
    stored = journal.request(path, identity, 1)
    assert stored == {"slot": 1, "state": "unconfirmed", "condition": "reference"}
    assert journal.request(path, identity, 1, "reference") == stored


def test_failed_measurement_is_terminal(tmp_path, monkeypatch):
    path = tmp_path / "failed.db"
    identity = journal.initialize(path)

    def failed(condition):
        raise RuntimeError("internal detail")

    monkeypatch.setattr(journal, "measure_condition", failed)
    result = journal.request(path, identity, 1, "bright")
    assert result == {"slot": 1, "condition": "bright", "state": "failed"}
    monkeypatch.setattr(journal, "measure_condition", lambda c: pytest.fail("unexpected replay"))
    assert journal.request(path, identity, 1, "bright") == result


def test_simultaneous_first_requests_dispatch_once(tmp_path, monkeypatch):
    path = tmp_path / "concurrent.db"
    identity = journal.initialize(path)
    start = Barrier(4)
    calls = []

    def measured(condition):
        calls.append(condition)
        return 128, 22

    def submit():
        start.wait(timeout=10)
        return journal.request(path, identity, 5, "reference")["state"]

    monkeypatch.setattr(journal, "measure_condition", measured)
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures = [pool.submit(submit) for _ in range(4)]
        states = [f.result(timeout=10) for f in futures]
    assert calls == ["reference"] and "succeeded" in states
    assert set(states) <= {"succeeded", "unconfirmed"}


def test_commit_failure_preserves_claim(tmp_path, monkeypatch):
    path = tmp_path / "busy.db"
    identity = journal.initialize(path)
    blocker = sqlite3.connect(path)

    def block_final_write(condition):
        blocker.execute("BEGIN IMMEDIATE")
        return 128, 22

    monkeypatch.setattr(journal, "measure_condition", block_final_write)
    monkeypatch.setattr(journal, "_connect", lambda p: sqlite3.connect(p, timeout=0))
    try:
        with pytest.raises(sqlite3.OperationalError, match="locked"):
            journal.request(path, identity, 1, "reference")
    finally:
        blocker.close()
    monkeypatch.setattr(journal, "measure_condition", lambda c: pytest.fail("unexpected replay"))
    assert journal.request(path, identity, 1, "reference")["state"] == "unconfirmed"


@pytest.mark.skipif(os.name != "nt", reason="Windows path and drive checks")
def test_reject_remote_device_and_redirected_paths_before_open(tmp_path, monkeypatch):
    def no_stat(path):
        pytest.fail("Path checked after remote or device destination")

    monkeypatch.setattr(Path, "lstat", no_stat)
    for path in (Path("//test.invalid/share/j.db"), tmp_path / "NUL", Path("C:relative.db")):
        with pytest.raises(journal.JournalError):
            journal.initialize(path)
    monkeypatch.setattr(journal, "_local_drive", lambda anchor: False)
    with pytest.raises(journal.JournalError, match="local drive"):
        journal.initialize(tmp_path / "remote.db")
    monkeypatch.setattr(journal, "_local_drive", lambda anchor: True)
    examined = []

    def redirected(path):
        examined.append(path)
        return SimpleNamespace(
            st_mode=stat.S_IFDIR,
            st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT if path == tmp_path else 0,
        )

    monkeypatch.setattr(Path, "lstat", redirected)
    with pytest.raises(journal.JournalError, match="redirected"):
        journal.initialize(tmp_path / "redirected.db")
    assert examined[-1] == tmp_path


def test_cli_lost_wrong_corrupt_and_existing_journal(tmp_path, capsys):
    path = tmp_path / "accounting.db"

    def run(*args, expected=0):
        assert main(["capture-probe", "--journal", str(path), *args]) == expected
        result = json.loads(capsys.readouterr().out)
        assert result["source"] == "synthetic" and result["inference_executed"] is False
        assert str(tmp_path) not in str(result)
        return result

    identity = run("init")["journal_id"]
    assert run("init", expected=2)["state"] == "error"
    assert run("status", identity, "1")["state"] == "not_found"
    first = run("run", identity, "1", "dim")
    assert first["luma_mean"] == 96
    assert run("run", identity, "1", "dim") == run("status", identity, "1") == first
    for slot, condition in (("1", "bright"), ("0", "dim"), ("65", "dim"), ("2", "unknown")):
        assert run("run", identity, slot, condition, expected=2)["state"] == "error"
    path.rename(tmp_path / "original.db")
    assert run("run", identity, "1", "dim", expected=2)["state"] == "error" and not path.exists()
    replacement = run("init")["journal_id"]
    assert (
        replacement != identity and run("run", identity, "1", "dim", expected=2)["state"] == "error"
    )
    assert run("status", replacement, "1")["state"] == "not_found"
    path.write_bytes(b"synthetic unreadable fixture")
    assert run("status", replacement, "1", expected=2)["state"] == "error"
    assert path.read_bytes() == b"synthetic unreadable fixture"
