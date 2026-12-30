"""6B. Stop a fictional sender at a precise transaction boundary in a child process."""

import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from factoryvision.domain.handoff_simulation import ACTORS, Step
from factoryvision.integration_drill import _START, _digest, _Journal, _require
from factoryvision.station_check import check_local_root, trial_root

_EXIT = 73
_CASES = ("before_commit", "before_receipt", "after_receipt")


def _send(receipt):
    sys.stdout.buffer.write(receipt)
    sys.stdout.buffer.flush()


def _sender():
    # A worker can only create its own new log in a disposable local directory.
    _require(sys.flags.isolated and not sys.stdin.isatty())
    request = sys.stdin.buffer.read(2)
    _require(len(request) == 1 and request[0] < len(_CASES))
    boundary = _CASES[request[0]]
    root = Path.cwd()
    check_local_root(root)
    _require(root.name.startswith("fv-handoff-") and not any(root.iterdir()))
    log = _Journal(root / "handoff.db")
    for step, expected in _START[:-1]:
        _require(log.record(step)[1] == expected)
    _send(log.head)
    with closing(sqlite3.connect(log.path.as_uri() + "?mode=rw", uri=True)) as db:
        _, result, receipt = log.append_pending(db, Step("request_review", 1))
        _require(result == "review_requested")
        if boundary != "before_commit":
            db.commit()
        if boundary == "after_receipt":
            _send(receipt)
        # Bypass normal connection cleanup only in this isolated child.
        os._exit(_EXIT)


def _interrupt(root, boundary):
    # Avoid re-importing the host's __main__ (e.g. a temporary Streamlit entry point).
    try:
        worker = subprocess.run(
            [sys.executable, "-I", "-B", "-m", "factoryvision.handoff_restart"],
            cwd=root,
            input=bytes([_CASES.index(boundary)]),
            capture_output=True,
            timeout=20,
        )
    except subprocess.TimeoutExpired:
        raise ValueError("Sender unavailable.") from None
    _require(worker.returncode == _EXIT and not worker.stderr)
    # Validate both the starter receipt and (if sent) the committed request.
    rows = [
        (index, step.event, step.number, ACTORS[step.event], result)
        for index, (step, result) in enumerate(_START, 1)
    ]
    expected = _digest(rows[:-1])
    if boundary == "after_receipt":
        expected += _digest(rows)
    _require(worker.stdout == expected)
    return _Journal(root / "handoff.db", retained_head=worker.stdout[-32:])


def _case(root, boundary):
    log = _interrupt(root, boundary)
    if boundary == "before_receipt":
        # A committed row with no corresponding supervisor receipt must stop replay.
        try:
            log.record(Step("boot"))
        except ValueError:
            with closing(sqlite3.connect(log.path.as_uri() + "?mode=ro", uri=True)) as db:
                rows = db.execute("SELECT event, number, result FROM simulation ORDER BY position")
                _require(rows.fetchall() == [(s.event, s.number, r) for s, r in _START])
            outcome = "receipt_mismatch_hold"
        else:
            raise ValueError("Unconfirmed journal accepted.")
    else:
        state, _ = log.record(Step("boot"))
        pending = boundary == "after_receipt"
        _require(state.manual and not state.connected and state.uncertain == pending)
        _require(state.outstanding == int(pending))
        _, events = log.evidence()
        expected = _START if pending else _START[:-1]
        _require(
            [(e["event"], e["number"], e["result"]) for e in events[:-1]]
            == [(step.event, step.number, result) for step, result in expected]
        )
        outcome = "manual_reconciliation" if pending else "manual_no_commit"
    return {"stopped": boundary, "outcome": outcome, "replayed_requests": 0}


def report():
    cases = []
    for boundary in _CASES:
        with TemporaryDirectory(dir=trial_root(), prefix="fv-handoff-") as directory:
            cases.append(_case(Path(directory).resolve(), boundary))
    return {
        "schema": "handoff-restart-v1",
        "source": "synthetic",
        "scenarios": cases,
        "supervisor_retained": True,
        "equipment_connected": False,
        "inference_executed": False,
        "deployment_allowed": False,
    }


if __name__ == "__main__":
    _sender()
