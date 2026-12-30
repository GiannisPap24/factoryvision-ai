"""6B. Exercise loss of a fictional supervisor and cold inspection of its last checkpoint."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from factoryvision.domain.handoff_simulation import ACTORS, State, Step, transition
from factoryvision.integration_drill import _START, _digest, _Journal, _require
from factoryvision.station_check import check_local_root, read_member, trial_root

_EXIT = 74
_PREFIX = "fv-supervisor-"
_FLOW = (*_START, (Step("receipt", 1), "receipt_confirmed"))
# Number of committed events, number covered by the published checkpoint, expected result.
_CASES = {
    "before_request": (3, 3, "manual_no_commit"),
    "request_unsealed": (4, 3, "receipt_mismatch_hold"),
    "request_pending": (4, 4, "manual_reconciliation"),
    "reply_unsealed": (5, 4, "receipt_mismatch_hold"),
    "reply_recorded": (5, 5, "manual_completed"),
}
_JOURNAL = "supervisor.db"
_HEAD = "checkpoint"
_NEXT = "checkpoint.next"


def _publish(root, head, *, interrupt=False):
    with (root / _NEXT).open("xb") as stream:
        _require(stream.write(head) == 32)
        stream.flush()
        os.fsync(stream.fileno())
    # A staged file cannot stand in for the last published receipt after a crash.
    if not interrupt:
        os.replace(root / _NEXT, root / _HEAD)


def _supervise(root, point):
    _require(not any(root.iterdir()))
    committed, published, _ = _CASES[point]
    log = _Journal(root / _JOURNAL)
    for position, (step, expected) in enumerate(_FLOW[:committed], 1):
        _require(log.record(step)[1] == expected)
        if position >= 3:
            _publish(root, log.head, interrupt=position > published)
    # Only this disposable supervisor exits. It leaves no in-memory state for the next process.
    os._exit(_EXIT)


def _inspect(root):
    # No write mode, no resumption, no real peer. Read only the published file.
    try:
        receipt = read_member(root, _HEAD, 32)
        _require(len(receipt) == 32)
    except (OSError, ValueError):
        return "checkpoint_unavailable_hold"
    try:
        read_member(root, _JOURNAL, 128 * 1024)
        log = _Journal(root / _JOURNAL, retained_head=receipt)
        state, rows = log.evidence()
    except (OSError, ValueError, sqlite3.Error):
        return "receipt_mismatch_hold"
    if (root / _NEXT).exists():
        return "receipt_mismatch_hold"
    # This drill only recognizes the five scripted events, even with a matching digest.
    actual = [(row["event"], row["number"], row["result"]) for row in rows]
    if len(rows) < 3 or actual != [(s.event, s.number, r) for s, r in _FLOW[: len(rows)]]:
        return "receipt_mismatch_hold"

    cold, result = transition(State(**state), Step("boot"))
    _require(result == "manual_on_start" and cold.manual and not cold.connected)
    _require(cold.uncertain == bool(cold.outstanding))
    connected, _ = transition(cold, Step("connect"))
    for number in (1, 2):
        unchanged, outcome = transition(connected, Step("request_review", number))
        _require(unchanged == connected and outcome in {"duplicate_suppressed", "request_blocked"})
    if connected.outstanding:
        for step in (Step("resume"), Step("receipt", 1), Step("verified_received", 1)):
            _require(transition(connected, step)[0] == connected)
        return "manual_reconciliation"
    return "manual_completed" if connected.last_issued else "manual_no_commit"


def _worker():
    _require(sys.flags.isolated and not sys.stdin.isatty())
    root = Path.cwd()
    check_local_root(root)
    _require(root.name.startswith(_PREFIX))
    task = sys.stdin.buffer.read(32).decode("ascii")
    if task == "inspect":
        print(_inspect(root), end="")
    else:
        _require(task in _CASES)
        _supervise(root, task)


def _run(root, task, expected_code):
    try:
        proc = subprocess.run(
            [sys.executable, "-I", "-B", "-m", "factoryvision.supervisor_drill"],
            input=task.encode("ascii"),
            cwd=root,
            capture_output=True,
            timeout=10,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Supervisor exercise unavailable.") from None
    _require(proc.returncode == expected_code and not proc.stderr)
    return proc.stdout


def _evidence(root, committed, published):
    # An expected hold must not mask a missing, damaged or wrongly ordered fixture.
    expected = [
        (idx, step.event, step.number, ACTORS[step.event], result)
        for idx, (step, result) in enumerate(_FLOW[:committed], 1)
    ]
    _require(read_member(root, _HEAD, 32) == _digest(expected[:published]))
    files = {_HEAD, _JOURNAL}
    if committed > published:
        files.add(_NEXT)
        _require(read_member(root, _NEXT, 32) == _digest(expected))
    _require({item.name for item in root.iterdir()} == files)
    data = read_member(root, _JOURNAL, 128 * 1024)
    with closing(sqlite3.connect((root / _JOURNAL).as_uri() + "?mode=ro", uri=True)) as db:
        _require(
            db.execute("SELECT * FROM simulation ORDER BY position LIMIT 6").fetchall() == expected
        )
    return data


def _case(root, point):
    committed, published, outcome = _CASES[point]
    _require(_run(root, point, _EXIT) == b"")
    before = _evidence(root, committed, published)
    # The second interpreter receives neither the crash point nor the expected outcome.
    _require(_run(root, "inspect", 0) == outcome.encode("ascii"))
    _require(_evidence(root, committed, published) == before)
    return {
        "stopped": point,
        "outcome": outcome,
        "committed_requests": int(committed >= 4),
        "replayed_requests": 0,
    }


def report():
    cases = []
    for point in _CASES:
        with TemporaryDirectory(dir=trial_root(), prefix=_PREFIX) as directory:
            cases.append(_case(Path(directory).resolve(), point))
    return {
        "schema": "supervisor-drill-v1",
        "source": "synthetic",
        "scenarios": cases,
        "supervisor_retained": False,
        "automatic_resume": False,
        "equipment_connected": False,
        "inference_executed": False,
        "deployment_allowed": False,
    }


if __name__ == "__main__":
    _worker()
