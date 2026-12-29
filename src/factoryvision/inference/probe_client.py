"""Server-side client for the Demo workspace. One bounded sequence per explicit action."""

import os
import re
import sqlite3
import stat
import time
from dataclasses import dataclass, replace
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock, Thread

from factoryvision import probe_api
from factoryvision.inference import probe_accounts, probe_activity, probe_audit
from factoryvision.inference import probe_store as store
from factoryvision.inference.capture_probe import CONDITIONS, pattern_png
from factoryvision.inference.probe_journal import checked_local_path
from factoryvision.inference.probe_service import Refused, Scope, cleanup_uncertain

DIRECTORY = Path(".factoryvision") / "diagnostics"
CHECKPOINT = Path(".factoryvision-recovery") / "checks.sqlite3-seal"
_MAX_SLOTS = 64
# One local Demo owner across Streamlit sessions. No background queue.
_CAPACITY = BoundedSemaphore(1)


def _check(ok):
    if not ok:
        raise ValueError("Invalid local diagnostic response.")


def _record(data):
    _check(isinstance(data, dict))
    keys = {"slot", "state", "condition", "dispatch_possible"}
    if data["state"] == "succeeded":
        keys.update(("luma_mean", "edge_contrast_rms"))
    _check(set(data) == keys and type(data["dispatch_possible"]) is bool)
    return store.Record(
        data["slot"],
        data["condition"],
        data["state"],
        int(data["dispatch_possible"]),
        data.get("luma_mean"),
        data.get("edge_contrast_rms"),
    )


def _response(endpoint, method, suffix="", payload=None):
    code, data = probe_api._call(endpoint, method, "/v1/probes" + suffix, payload)
    _check(type(data) is dict)
    _check(data.pop("source") == "synthetic" and data.pop("inference_executed") is False)
    if method == "POST" and payload is not None:
        if code == 429 and data == {"error": "busy"}:
            raise Refused("busy")
        if code == 503 and data == {"error": "reconciliation_required"}:
            raise Refused("reconciliation_required")
    _check(code in (200, 202))
    return code, data


def _records(endpoint):
    code, data = _response(endpoint, "GET")
    _check(code == 200 and set(data) == {"records"} and type(data["records"]) is list)
    _check(len(data["records"]) <= _MAX_SLOTS)
    rows = tuple(_record(row) for row in data["records"])
    # The workbench owns this dedicated journal and allocates consecutive slots.
    _check(all(row.slot == i and row.state in store.TERMINAL for i, row in enumerate(rows, 1)))
    return rows


def _step(endpoint, slot, condition, action, previous, frame=None):
    if action == "submit":
        code, data = _response(endpoint, "POST", f"/{slot}/frames/{condition}", frame)
    elif action == "cancel":
        code, data = _response(endpoint, "POST", f"/{slot}/cancel")
    else:
        code, data = _response(endpoint, "GET", f"/{slot}")
    row = _record(data)
    _check(row.slot == slot and row.condition == condition)
    _check((code == 202) == (row.state in store.ACTIVE))
    if previous:
        _check(row.charged >= previous.charged)
        if previous.state == "cancelling":
            _check(row.state in ("cancelling", "cancelled", *store.UNCERTAIN))
    return row


def _folder(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    _check(stat.S_ISDIR(info.st_mode))
    return True


def _journal(root, previous, *, create, audit_dir=None):
    """Only Run may provision the directory. A partial set is never replaced."""
    directory = checked_local_path(Path(root) / DIRECTORY)
    path = directory / "checks.sqlite3"
    marker = checked_local_path(directory / "owner.id")
    checkpoint = checked_local_path(Path(root) / CHECKPOINT)
    profile = store.profile_seal(path)
    registered = _folder(profile.parent)
    retained = _folder(checkpoint.parent)
    if not _folder(directory):
        _check(not retained and not registered)
        store.require_unused_location(path)
        if audit_dir is not None:
            probe_audit.inspect_log(audit_dir, unused_root=directory.parents[1])
        _check(
            previous is None
            or (not previous.identity and not previous.rows and previous.problem != "storage")
        )
        if not create:
            return None
        profile.parent.mkdir(mode=0o700, parents=True, exist_ok=False)
        checkpoint.parent.mkdir(mode=0o700, parents=True, exist_ok=False)
        directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        seals = store.WorkbenchSeals(checkpoint, profile, audit_dir)
        identity = store.initialize(path, checkpoint=seals)
        with marker.open("x", encoding="ascii") as output:
            output.write(identity)
            output.flush()
            os.fsync(output.fileno())
    else:
        info = marker.lstat()
        _check(stat.S_ISREG(info.st_mode) and info.st_nlink == 1 and info.st_size == 32)
        with marker.open("rb") as source:
            identity = source.read(33).decode("ascii")
        _check(re.fullmatch("[a-f0-9]{32}", identity))
        if previous and (previous.identity or create):
            _check(identity == previous.identity)
        if not registered:
            # Only a verified earlier binding can open without a profile receipt.
            _check(not create and audit_dir is None)
            return path, identity, checkpoint if retained else None
        _check(retained)
        seals = store.WorkbenchSeals(checkpoint, profile, audit_dir)
    return path, identity, seals


@dataclass(frozen=True)
class HistoryCheck:
    """Point-in-time comparison. Never identifies the owner of a lost response."""

    status: str
    reason: str = ""
    slot_count: int = 0
    event_count: int = 0
    last_event: dict | None = None
    reference_count: int | None = None


def verify_history(root=None, *, previous=None, compare=False, session=None):
    """Read the configured history without starting a listener or recovering a slot."""
    try:
        root = Path.cwd() if root is None else root
        probe_accounts.require(root, session, "supervisor")
    except (OSError, probe_accounts.Denied):
        return HistoryCheck("unverified", "access")
    snapshots = []
    check = _verify_history(root, previous, compare, snapshots)
    if session is not None:
        try:
            probe_activity.record_review(
                root,
                session,
                "compare" if compare else "verify",
                check.status,
                count=check.slot_count,
                events=check.event_count,
                covered=check.reference_count or 0,
                snapshot=snapshots[0] if snapshots else b"",
            )
        except probe_accounts.Denied:
            return HistoryCheck("unverified", "activity")
    return check


def _verify_history(root, previous, compare, snapshots):
    reference = os.environ.get(probe_audit.REFERENCE_ENVIRONMENT) if compare else None
    if compare and not reference:
        return HistoryCheck("unverified", "reference_unavailable")
    configured = os.environ.get(probe_audit.ENVIRONMENT)
    if not configured:
        return HistoryCheck("unverified", "audit_unavailable")
    if not _CAPACITY.acquire(blocking=False):
        return HistoryCheck("unverified", "busy")
    try:
        journal = _journal(
            root,
            previous,
            create=False,
            audit_dir=Path(configured),
        )
        if journal is None:
            return HistoryCheck("unverified", "evidence_unavailable" if compare else "not_started")
        count, events, reference_count = store.verify_history(
            *journal, reference_dir=reference, observe=snapshots.append
        )
        last = events[-1] if events else None
        unresolved = last is not None and last["intended_state"] in (
            *store.ACTIVE,
            *store.UNCERTAIN,
        )
        return HistoryCheck(
            "unresolved" if unresolved else "consistent",
            slot_count=count,
            event_count=len(events),
            last_event=last,
            reference_count=reference_count,
        )
    except probe_audit.ReferenceUnavailable:
        return HistoryCheck("unverified", "reference_unavailable")
    except probe_audit.ReferenceMismatch:
        return HistoryCheck("unverified", "reference_mismatch")
    except store.SidecarPresent:
        return HistoryCheck("unverified", "sidecar_present")
    except probe_audit.AuditError:
        return HistoryCheck("unverified", "audit_unavailable")
    except sqlite3.OperationalError as exc:
        if getattr(exc, "sqlite_errorcode", None) in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
            return HistoryCheck("unverified", "busy")
        return HistoryCheck("unverified", "evidence_unavailable")
    except Exception:
        return HistoryCheck("unverified", "evidence_unavailable")
    finally:
        _CAPACITY.release()


def review_local(root, session):
    """Read an unaudited local log for a supervisor, without an API or recovery."""
    if not _CAPACITY.acquire(blocking=False):
        return None
    try:
        if session is None or os.environ.get(probe_audit.ENVIRONMENT):
            return None
        probe_accounts.require(root, session, "supervisor")
        journal = _journal(root, None, create=False)
        if journal is None:
            probe_activity.record_review(root, session, "review", "empty")
            return ()
        path, identity, seals = journal
        if not isinstance(seals, store.WorkbenchSeals):
            return None
        snapshots = []
        rows = store.earlier_records(path, identity, checkpoint=seals, observe=snapshots.append)
        probe_activity.record_review(
            root, session, "review", "read", count=len(rows), snapshot=snapshots[0]
        )
        return rows
    except Exception:
        return None
    finally:
        _CAPACITY.release()


def activity_history(root, session):
    """Only show the activity of the corresponding, intact local request journal."""
    return _activity_snapshot(root, session, rotate=False)


def archive_activity(root, session, *, confirm=None):
    """Administrator maintenance. Never accept a path or a list of rows from the UI."""
    return _activity_snapshot(root, session, rotate=True, confirm=confirm)


def _activity_snapshot(root, session, *, rotate, confirm=None):
    if session is None or not _CAPACITY.acquire(blocking=False):
        return None
    try:
        probe_accounts.require(root, session, "administrator" if rotate else "supervisor")
        if rotate and (probe_audit.REFERENCE_ENVIRONMENT in os.environ or cleanup_uncertain()):
            return None
        configured = os.environ.get(probe_audit.ENVIRONMENT)
        journal = _journal(
            root, None, create=False, audit_dir=Path(configured) if configured else None
        )
        snapshots = []
        count = 0
        if journal is not None:
            path, identity, seals = journal
            if not isinstance(seals, store.WorkbenchSeals):
                return None
            if configured:
                count, events, _ = store.verify_history(*journal, observe=snapshots.append)
                if rotate:
                    states = {event["slot"]: event["intended_state"] for event in events}
                    if any(state in (*store.ACTIVE, *store.UNCERTAIN) for state in states.values()):
                        return None
            else:
                rows = store.earlier_records(
                    path, identity, checkpoint=seals, observe=snapshots.append, remember=False
                )
                count = len(rows)
                if rotate and any(r.state in (*store.ACTIVE, *store.UNCERTAIN) for r in rows):
                    return None
        snapshot = snapshots[0] if snapshots else b""
        if rotate:
            return probe_activity.rotate(
                root, session, snapshot=snapshot, count=count, confirm=confirm
            )
        return probe_activity.history(root, session, snapshot=snapshot, count=count)
    except Exception:
        return None
    finally:
        _CAPACITY.release()


@dataclass(frozen=True)
class Delivery:
    """Client observations, excluding listener startup and shutdown. Never journaled."""

    slot: int
    byte_count: int
    prepare_ns: int
    submit_ns: int
    wait_ns: int

    @property
    def elapsed_ns(self):
        return self.prepare_ns + self.submit_ns + self.wait_ns


def _continues(old, current):
    """A final status must preserve everything observed before the connection closed."""
    if old.state not in store.ACTIVE:
        return old == current
    return (
        old.slot == current.slot
        and old.condition == current.condition
        and old.charged <= current.charged
        and (
            old.state != "cancelling"
            or (old.charged == current.charged and current.state in ("cancelled", *store.UNCERTAIN))
        )
    )


@dataclass(frozen=True)
class Review:
    """Session-only target. A later owner could reuse an unreserved slot."""

    slot: int
    condition: str
    observed: store.Record | None


@dataclass(frozen=True)
class Progress:
    identity: str = ""
    rows: tuple[store.Record, ...] = ()
    plan: tuple[str, ...] = ()
    deliveries: tuple[Delivery, ...] = ()
    start: int = 0
    attempting: str = ""
    busy: bool = False
    problem: str = ""
    review: Review | None = None
    audit_enabled: bool = False

    @property
    def recovered(self):
        """Only identify an outcome after a successful refresh of the original journal."""
        target = self.review
        if (
            self.busy
            or self.problem
            or not target
            or not target.observed
            or not 1 <= target.slot <= len(self.rows)
        ):
            return None
        row = self.rows[target.slot - 1]
        if (
            row.slot == target.slot
            and row.condition == target.condition
            and row.state in store.TERMINAL
            and _continues(target.observed, row)
        ):
            return row
        return None

    @property
    def remaining(self):
        return _MAX_SLOTS - len(self.rows)

    @property
    def blocked(self):
        return bool(
            self.problem
            in (
                "access",
                "activity",
                "audit",
                "storage",
                "unconfirmed",
                "changed",
                "legacy",
                "busy",
                "reconciliation_required",
            )
            or (self.review is not None and self.recovered is None)
            or any(row.state in store.UNCERTAIN for row in self.rows)
        )

    @property
    def current(self):
        return self.rows[self.start :]


class CheckRun:
    """Own a short-lived listener off the UI thread, even if the browser goes away."""

    def __init__(self, root, previous=None, plan=(), *, audit_dir=None, session=None):
        self._session = session
        _check(previous is None or not previous.busy)
        if plan:
            _check(previous is not None and not previous.blocked)
            _check(
                type(plan) is tuple
                and (plan == CONDITIONS or (len(plan) == 1 and plan[0] in CONDITIONS))
            )
            _check(1 <= len(plan) <= previous.remaining)
        self._audit_dir = audit_dir
        self._stop = Event()
        self._lock = Lock()
        self._progress = replace(
            previous or Progress(),
            plan=plan,
            deliveries=(),
            review=previous.review if previous and not plan else None,
            audit_enabled=audit_dir is not None,
            start=len(previous.rows) if previous else 0,
            attempting="",
            busy=True,
            problem="",
        )
        thread = Thread(
            target=self._execute, args=(root, previous), name="fv-demo-checks", daemon=True
        )
        if not _CAPACITY.acquire(blocking=False):
            self._update(busy=False, problem="busy")
            return
        try:
            thread.start()
        except RuntimeError:
            _CAPACITY.release()
            self._update(busy=False, problem="storage")

    def snapshot(self):
        with self._lock:
            return self._progress

    def _update(self, **changes):
        with self._lock:
            self._progress = replace(self._progress, **changes)

    def cancel(self):
        self._stop.set()

    @property
    def cancelling(self):
        return self._stop.is_set()

    def _execute(self, root, previous):
        failure = "storage"
        try:
            probe_accounts.require(root, self._session, "operator")
            if probe_audit.REFERENCE_ENVIRONMENT in os.environ:
                raise probe_accounts.Denied()
            plan = self.snapshot().plan
            submit = bool(plan)
            if submit and cleanup_uncertain():
                self._update(problem="reconciliation_required")
                return
            if previous and previous.audit_enabled and self._audit_dir is None:
                raise probe_audit.AuditError()
            journal = _journal(root, previous, create=submit, audit_dir=self._audit_dir)
            if journal is None:
                if cleanup_uncertain():
                    self._update(problem="reconciliation_required")
                return
            path, identity, checkpoint = journal
            if not isinstance(checkpoint, store.WorkbenchSeals):
                rows = store.earlier_records(path, identity, checkpoint=checkpoint)
                self._update(identity=identity, rows=rows, start=len(rows), problem="legacy")
                return
            scope = Scope(len(previous.rows) + 1, plan, frames=True) if submit else Scope()
            with probe_api.serve(
                path, identity, checkpoint=checkpoint, scope=scope, session=self._session
            ) as endpoint:
                rows = _records(endpoint)
                if previous is not None:
                    # Previously acknowledged terminal slots must never disappear or change.
                    _check(len(rows) >= len(previous.rows))
                    for old in previous.rows:
                        current = rows[old.slot - 1]
                        _check(_continues(old, current))
                    if previous.review and previous.review.observed:
                        observed = previous.review.observed
                        _check(
                            observed.slot <= len(rows)
                            and _continues(observed, rows[observed.slot - 1])
                        )
                    if submit and rows != previous.rows:
                        self._update(problem="changed")
                        return
                self._update(identity=identity, rows=rows, start=len(rows))
                if cleanup_uncertain():
                    self._update(problem="reconciliation_required")
                    return
                failure = "unconfirmed"
                try:
                    self._sequence(endpoint, rows)
                except Refused:
                    raise
                except Exception:
                    self._remember_request(endpoint)
                    raise
        except Refused as exc:
            if str(exc) in ("busy", "reconciliation_required"):
                self._update(problem=str(exc))
            else:
                self._update(problem=failure)
        except probe_accounts.Denied:
            self._update(problem="access")
        except probe_activity.Unavailable:
            self._update(problem="activity")
        except probe_audit.AuditError:
            self._update(problem="audit")
        except sqlite3.OperationalError as exc:
            self._update(
                problem="busy"
                if getattr(exc, "sqlite_errorcode", None) == sqlite3.SQLITE_BUSY
                else failure
            )
        except Exception:
            # Never render an exception, request body, endpoint or credential. Do not retry.
            self._update(problem=failure)
        finally:
            _CAPACITY.release()
            self._update(busy=False)

    def _remember_request(self, endpoint):
        """Capture a reservation while this listener still owns the exclusive log."""
        view = self.snapshot()
        if view.attempting:
            slot = len(view.rows) + 1
            try:
                # The submit reply was lost. One bounded read, never another POST.
                row = _step(endpoint, slot, view.attempting, "status", None)
            except Exception:
                row = None
            self._update(review=Review(slot, view.attempting, row))
        elif view.current and view.current[-1].state in store.ACTIVE:
            # A poll or cancellation failed after an acknowledged reservation.
            row = view.current[-1]
            self._update(review=Review(row.slot, row.condition, row))

    def _sequence(self, endpoint, rows):
        for condition in self.snapshot().plan:
            if self._stop.is_set():
                self._update(problem="stopped")
                return
            slot = len(rows) + 1
            deadline = time.monotonic() + 15
            started = time.perf_counter_ns()
            frame = pattern_png(condition)
            prepared = time.perf_counter_ns()
            if self._stop.is_set():
                self._update(problem="stopped")
                return
            self._update(attempting=condition)
            row = _step(endpoint, slot, condition, "submit", None, frame)
            accepted = time.perf_counter_ns()
            self._update(rows=rows + (row,), attempting="")
            requested = False
            while row.state in store.ACTIVE:
                if requested:
                    time.sleep(0.08)
                else:
                    self._stop.wait(0.08)
                _check(time.monotonic() < deadline)
                cancel = self._stop.is_set() and not requested
                requested |= cancel
                row = _step(endpoint, slot, condition, "cancel" if cancel else "status", row)
                self._update(rows=rows + (row,))
            observed = time.perf_counter_ns()
            delivery = Delivery(
                slot, len(frame), prepared - started, accepted - prepared, observed - accepted
            )
            self._update(deliveries=self.snapshot().deliveries + (delivery,))
            rows += (row,)
            if row.state != "succeeded":
                return
