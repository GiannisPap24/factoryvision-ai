"""Disposable A/B release rehearsal with real package bytes and fictional records."""

import hashlib
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory

from factoryvision import release_pair, station_check

_SAMPLE = b'{"schema":1,"synthetic":true,"records":[1,2,3]}'
_PHASES = {
    "prepared": ("trial",),
    "trial": ("accepted", "rolled_back"),
    "accepted": ("rolled_back",),
    "rolled_back": (),
}


def _require(ok):
    if not ok:
        raise ValueError("Update rehearsal stopped.")


def _matches(root, name, size, fingerprint):
    try:
        raw = station_check.read_member(root, name, size)
    except (OSError, ValueError):
        return False
    return len(raw) == size and hashlib.sha256(raw).hexdigest() == fingerprint


class _Trial:
    """Single supervisor. Reopen SQLite for every transition in its private directory."""

    def __init__(self, root, previous, candidate):
        self.root = root
        self.db = (root / "selector.db").as_uri() + "?mode=rw"
        self.committed = ["prepared"]
        self.pins = {}
        for name, release in (("previous", previous), ("candidate", candidate)):
            self.pins[name] = (len(release.data), release.fingerprint)
            with (root / f"{name}.whl").open("xb") as stream:
                stream.write(release.data)
        self.snapshot = (len(_SAMPLE), hashlib.sha256(_SAMPLE).hexdigest())
        for name in ("records.json", "backup.json"):
            with (root / name).open("xb") as stream:
                stream.write(_SAMPLE)
        path = root / "selector.db"
        path.touch(exist_ok=False)
        with closing(sqlite3.connect(path)) as db:
            db.execute("CREATE TABLE history (seq INTEGER PRIMARY KEY, phase TEXT NOT NULL) STRICT")
            db.execute("INSERT INTO history VALUES(1, 'prepared')")
            db.commit()

    def _history(self, db):
        rows = db.execute("SELECT seq,phase FROM history ORDER BY seq LIMIT 5").fetchall()
        _require(rows and rows[0] == (1, "prepared"))
        for index, (seq, phase) in enumerate(rows[1:], 1):
            _require(seq == index + 1 and phase in _PHASES[rows[index - 1][1]])
        phases = [row[1] for row in rows]
        _require(phases == self.committed)
        return phases

    def _intact(self, target):
        return (
            _matches(self.root, "records.json", *self.snapshot)
            and _matches(self.root, "backup.json", *self.snapshot)
            and _matches(self.root, "previous.whl", *self.pins["previous"])
            and (
                target == "previous"
                or _matches(self.root, "candidate.whl", *self.pins["candidate"])
            )
        )

    def move(self, phase, *, interrupt=False):
        with closing(sqlite3.connect(self.db, uri=True)) as db:
            db.execute("BEGIN IMMEDIATE")
            history = self._history(db)
            _require(phase in _PHASES[history[-1]])
            target = "previous" if phase == "rolled_back" else "candidate"
            if not self._intact(target):
                return "hold"
            db.execute("INSERT INTO history VALUES(?,?)", (len(history) + 1, phase))
            if interrupt:
                # Close without committing the selector. No change should be visible on reopen.
                return "interrupted"
            db.commit()
            self.committed.append(phase)
            return phase

    def recover(self):
        with closing(sqlite3.connect(self.db, uri=True)) as db:
            phase = self._history(db)[-1]
        if phase == "trial":
            return self.move("rolled_back")
        target = "candidate" if phase == "accepted" else "previous"
        return phase if self._intact(target) else "hold"

    def history(self):
        with closing(sqlite3.connect(self.db, uri=True)) as db:
            return self._history(db)


_EXPECTED = {
    "operator_rollback": "rolled_back",
    "interrupted_switch": "prepared",
    "unconfirmed_restart": "rolled_back",
    "damaged_candidate": "rolled_back",
    "changed_records": "hold",
    "lost_backup": "hold",
    "damaged_previous": "hold",
}


def _scenario(root, previous, candidate, name):
    trial = _Trial(root, previous, candidate)
    interrupt = name == "interrupted_switch"
    result = trial.move("trial", interrupt=interrupt)
    _require(result == ("interrupted" if interrupt else "trial"))
    if name == "operator_rollback":
        _require(trial.move("accepted") == "accepted" and trial.recover() == "accepted")
        _require(trial.move("rolled_back") == "rolled_back")
    elif name == "damaged_candidate":
        (root / "candidate.whl").write_bytes(b"damaged")
        _require(trial.move("accepted") == "hold")
    elif name == "changed_records":
        (root / "records.json").write_bytes(b'{"synthetic":true,"records":[1,2,3,4]}')
    elif name == "lost_backup":
        (root / "backup.json").unlink()
    elif name == "damaged_previous":
        (root / "previous.whl").write_bytes(b"damaged")
    before = (root / "records.json").read_bytes()
    outcome = trial.recover()
    _require(outcome == _EXPECTED[name])
    _require(before == (root / "records.json").read_bytes())
    return {"scenario": name, "history": trial.history(), "outcome": outcome}


def report(previous, candidate):
    comparison = release_pair.compare(previous, candidate)
    _require(comparison["status"] == "REVIEW_REQUIRED")
    results = []
    for name in _EXPECTED:
        with TemporaryDirectory(dir=station_check.trial_root(), prefix="fv-release-") as directory:
            results.append(_scenario(Path(directory).resolve(), previous, candidate, name))
    return {
        "schema": "update-drill-v1",
        "comparison": comparison,
        "scenarios": results,
        "records": "synthetic",
        "active_installation_changed": False,
        "packages_executed": False,
        "deployment_allowed": False,
    }
