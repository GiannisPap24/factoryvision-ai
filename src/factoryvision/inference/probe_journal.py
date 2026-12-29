"""Restart-aware accounting for fixed synthetic probes on a trusted local filesystem."""

import os
import sqlite3
import stat
from contextlib import closing
from ntpath import isreserved
from pathlib import Path, PureWindowsPath
from uuid import uuid4

from factoryvision.inference.capture_probe import CONDITIONS, measure_condition


class JournalError(ValueError):
    """Public, path-free request or journal error."""


def _local_drive(anchor):
    from ctypes import windll

    return windll.kernel32.GetDriveTypeW(anchor) in (2, 3, 6)


def checked_local_path(path: Path) -> Path:
    windows = PureWindowsPath(path)
    if windows.drive.startswith("\\") or (windows.drive and not windows.root):
        raise JournalError("Choose a journal on a local drive.")
    if any(isreserved(part) for part in windows.parts if part != windows.anchor):
        raise JournalError("Choose a regular local journal file.")
    absolute = Path(os.path.abspath(path))
    if os.name == "nt" and (absolute.drive.startswith("\\") or not _local_drive(absolute.anchor)):
        raise JournalError("Choose a journal on a local drive.")
    # Check ancestors top down, before following any directory junction to another volume.
    for part in (*reversed(absolute.parents), absolute):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        if (
            stat.S_ISLNK(info.st_mode)
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ):
            raise JournalError("Choose a journal outside links and redirected directories.")
    return absolute


def _connect(path: Path):
    # mode=rw refuses a missing journal. Only initialize() may create a file.
    return sqlite3.connect(path.as_uri() + "?mode=rw", uri=True, timeout=2)


def initialize(path: Path) -> str:
    path = checked_local_path(path)
    journal_id = uuid4().hex
    with path.open("xb"):
        pass
    with closing(_connect(path)) as db, db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE probe_journal_v1 (journal_id TEXT PRIMARY KEY) STRICT")
        db.execute("INSERT INTO probe_journal_v1 VALUES (?)", (journal_id,))
        db.execute("""
            CREATE TABLE probes (
                slot INTEGER PRIMARY KEY CHECK(slot BETWEEN 1 AND 64),
                condition TEXT NOT NULL,
                state TEXT NOT NULL CHECK(state IN ('unconfirmed', 'succeeded', 'failed')),
                mean REAL, contrast REAL,
                CHECK ((state = 'succeeded' AND mean IS NOT NULL AND contrast IS NOT NULL
                    AND mean BETWEEN 0 AND 255 AND contrast BETWEEN 0 AND 255)
                    OR (state != 'succeeded' AND mean IS NULL AND contrast IS NULL))
            ) STRICT
        """)
    return journal_id


def _record(db, slot):
    row = db.execute(
        "SELECT condition, state, mean, contrast FROM probes WHERE slot = ?", (slot,)
    ).fetchone()
    if row is None:
        return {"slot": slot, "state": "not_found"}
    condition, state, mean, contrast = row
    record = {"slot": slot, "condition": condition, "state": state}
    if state == "succeeded":
        record.update(luma_mean=mean, edge_contrast_rms=contrast)
    return record


def request(path: Path, journal_id: str, slot: int, condition: str | None = None) -> dict:
    """Omit the condition to query. A committed claim is never dispatched a second time."""
    if type(slot) is not int or not 1 <= slot <= 64:
        raise JournalError("Choose a request slot from 1 to 64.")
    if condition is not None and condition not in CONDITIONS:
        raise JournalError("Unknown capture condition.")
    with closing(_connect(checked_local_path(path))) as db:
        db.execute("PRAGMA synchronous=FULL")
        with db:
            db.execute("BEGIN IMMEDIATE" if condition is not None else "BEGIN")
            if db.execute("SELECT journal_id FROM probe_journal_v1").fetchall() != [(journal_id,)]:
                raise JournalError("Journal identity mismatch.")
            record = _record(db, slot)
            if condition is None:
                return record
            if record["state"] != "not_found":
                if record["condition"] != condition:
                    raise JournalError("Request slot already belongs to another condition.")
                return record
            db.execute(
                "INSERT INTO probes (slot, condition, state) VALUES (?, ?, 'unconfirmed')",
                (slot, condition),
            )
        # The claim has committed and the writer lock is released before work begins.
        # An interruption here or during final commit leaves no permission to replay.
        try:
            mean, contrast = measure_condition(condition)
        except (ValueError, OSError, RuntimeError, MemoryError):
            state, mean, contrast = "failed", None, None
        else:
            state = "succeeded"
        with db:
            db.execute(
                "UPDATE probes SET state = ?, mean = ?, contrast = ? WHERE slot = ?",
                (state, mean, contrast, slot),
            )
        return _record(db, slot)
