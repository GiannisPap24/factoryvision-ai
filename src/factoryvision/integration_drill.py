"""Temporary offline 6B exercises with simulated peer and operator events only."""

import hashlib
import json
import sqlite3
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
from tempfile import TemporaryDirectory

from factoryvision.domain.handoff_simulation import ACTORS, MAX_EVENTS, State, Step, transition
from factoryvision.station_check import trial_root

_TABLE = """CREATE TABLE simulation (
    position INTEGER PRIMARY KEY, event TEXT NOT NULL, number INTEGER NOT NULL,
    actor TEXT NOT NULL, result TEXT NOT NULL
) STRICT"""


def _require(ok):
    if not ok:
        raise ValueError("Simulation evidence unavailable.")


def _digest(rows):
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("ascii")).digest()


class _Journal:
    """One trusted simulator owns the temporary file and a separate in-memory receipt."""

    def __init__(self, path, *, retained_head=None):
        self.path = path
        if retained_head is not None:
            _require(type(retained_head) is bytes and len(retained_head) == 32)
            self.head = retained_head
            return
        with path.open("xb"):
            pass
        with closing(sqlite3.connect(path)) as db:
            db.execute(_TABLE)
        self.head = _digest([])

    def _read(self, db):
        rows = db.execute(
            "SELECT * FROM simulation ORDER BY position LIMIT ?", (MAX_EVENTS + 1,)
        ).fetchall()
        _require(len(rows) <= MAX_EVENTS and _digest(rows) == self.head)
        state = State()
        for index, (position, kind, number, actor, result) in enumerate(rows, 1):
            step = Step(kind, number)
            state, expected = transition(state, step)
            _require(index == position and actor == ACTORS[kind] and result == expected)
        return state, rows

    def append_pending(self, db, step):
        # The caller either commits and keeps the new receipt or abandons the transaction.
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("BEGIN IMMEDIATE")
        state, rows = self._read(db)
        _require(len(rows) < MAX_EVENTS and (rows or step.event == "boot"))
        state, result = transition(state, step)
        row = (len(rows) + 1, step.event, step.number, ACTORS[step.event], result)
        db.execute("INSERT INTO simulation VALUES (?,?,?,?,?)", row)
        return state, result, _digest([*rows, row])

    def record(self, step):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=rw", uri=True)) as db:
            state, result, receipt = self.append_pending(db, step)
            db.commit()
            self.head = receipt
            return state, result

    def evidence(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            state, rows = self._read(db)
        fields = ("position", "event", "number", "actor", "result")
        return asdict(state), [dict(zip(fields, row, strict=True)) for row in rows]


_START = (
    (Step("boot"), "manual_on_start"),
    (Step("connect"), "link_available"),
    (Step("resume"), "simulation_enabled"),
    (Step("request_review", 1), "review_requested"),
)
SCENARIOS = {
    "duplicate": (
        (Step("request_review", 1), "duplicate_suppressed"),
        (Step("receipt", 2), "receipt_ignored"),
        (Step("receipt", 1), "receipt_confirmed"),
        (Step("request_review", 1), "duplicate_suppressed"),
        (Step("receipt", 1), "receipt_ignored"),
    ),
    "link_loss": (
        (Step("disconnect"), "link_lost"),
        (Step("request_review", 2), "request_blocked"),
        (Step("connect"), "link_available"),
        (Step("resume"), "resume_blocked"),
        (Step("receipt", 1), "receipt_ignored"),
        (Step("verified_received", 1), "reconciliation_blocked"),
        (Step("takeover"), "manual_control"),
        (Step("verified_received", 1), "verified_received"),
        (Step("resume"), "simulation_enabled"),
        (Step("request_review", 1), "duplicate_suppressed"),
    ),
    "timeout": (
        (Step("timeout", 1), "outcome_unknown"),
        (Step("receipt", 1), "receipt_ignored"),
        (Step("takeover"), "manual_control"),
        (Step("verified_missing", 1), "verified_missing"),
        (Step("request_review", 1), "duplicate_suppressed"),
        (Step("request_review", 2), "request_blocked"),
        (Step("resume"), "simulation_enabled"),
        (Step("request_review", 2), "review_requested"),
        (Step("receipt", 2), "receipt_confirmed"),
    ),
    "restart_unresolved": (
        (Step("boot"), "manual_on_start"),
        (Step("connect"), "link_available"),
        (Step("request_review", 1), "duplicate_suppressed"),
        (Step("receipt", 1), "receipt_ignored"),
        (Step("takeover"), "manual_control"),
        (Step("verified_missing", 2), "reconciliation_blocked"),
        (Step("resume"), "resume_blocked"),
    ),
}


def run(name):
    """Return only the ordered fictional audit and state. No persistent station data."""
    with TemporaryDirectory(dir=trial_root(), prefix="fv-simulation-") as directory:
        log = _Journal(Path(directory).resolve() / "events.sqlite3")
        for step, expected in (*_START, *SCENARIOS[name]):
            _, result = log.record(step)
            _require(result == expected)
        state, rows = log.evidence()
        issued = [r["number"] for r in rows if r["result"] == "review_requested"]
        unresolved = name == "restart_unresolved"
        _require(issued == ([1, 2] if name == "timeout" else [1]))
        _require(state["uncertain"] == state["manual"] == unresolved)
        _require(state["outstanding"] == int(unresolved))
        return {"scenario": name, "final": state, "issued": issued, "events": rows}


def report():
    return {
        "schema": "integration-drill-v1",
        "source": "synthetic",
        "equipment_connected": False,
        "inference_executed": False,
        "deployment_allowed": False,
        "scenarios": [run(name) for name in SCENARIOS],
    }
