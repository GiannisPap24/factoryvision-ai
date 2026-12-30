"""Async admission, cancellation and reconciliation for one synthetic worker."""

from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path
from threading import BoundedSemaphore, Event, Lock, Thread

from factoryvision.inference import probe_accounts, probe_activity, probe_worker
from factoryvision.inference import probe_store as store
from factoryvision.inference.capture_probe import CONDITIONS, require_pattern

# Shared by all supervisors in this process, including separate journals.
_WORKER = BoundedSemaphore(1)
REHEARSAL_DIRECTORY = "inference-rehearsal-v1"
_CLEANUP_UNCERTAIN = Event()


def cleanup_uncertain():
    """This process cannot attest that its previous worker has stopped."""
    return _CLEANUP_UNCERTAIN.is_set()


class Refused(Exception):
    """Fixed response codes without request data or system errors."""


def _validate_slot(slot):
    if type(slot) is not int or not 1 <= slot <= 64:
        raise Refused("invalid_request")


@dataclass(frozen=True)
class Scope:
    """One Demo action. An empty plan grants status access only."""

    first: int = 1
    plan: tuple[str, ...] = ()
    frames: bool = False

    def __post_init__(self):
        _validate_slot(self.first)
        if (
            type(self.frames) is not bool
            or (self.frames and not self.plan)
            or type(self.plan) is not tuple
            or not (
                self.plan in ((), CONDITIONS)
                or (len(self.plan) == 1 and self.plan[0] in CONDITIONS)
            )
            or self.first + len(self.plan) > 65
        ):
            raise Refused("invalid_request")

    def require(self, slot, condition=None):
        offset = slot - self.first
        if not 0 <= offset < len(self.plan) or (
            condition is not None and condition != self.plan[offset]
        ):
            raise Refused("forbidden")


class _Supervisor:
    def __init__(self, ledger, scope, authorize=None, recorder=None):
        self._writer = recorder if recorder is not None else ledger
        self._authorize = authorize
        self._scope = scope
        # A stale session can still inspect the log, but cannot add or cancel anything.
        if scope is not None and sorted(ledger.records) != list(range(1, scope.first)):
            self._scope = Scope()
        self._ledger = ledger
        self._lock = Lock()
        self._closing = False
        self._task = None
        self._cancel = Event()
        for row in ledger.records.values():
            if row.state in store.ACTIVE:
                # The exclusive lock proves the previous owner is gone, not its outcome.
                self._writer.save(replace(row, state="interrupted"))

    def _check(self):
        if self._authorize is not None:
            self._authorize()
        if self._closing or not self._ledger.available:
            raise store.Unavailable()

    @property
    def permits_actions(self):
        """A blocked journal never issues action credentials, even to a standalone owner."""
        return (
            (self._scope is None or bool(self._scope.plan))
            and not cleanup_uncertain()
            and not any(row.state in store.UNCERTAIN for row in self._ledger.records.values())
        )

    def status(self, slot):
        _validate_slot(slot)
        with self._lock:
            self._check()
            if slot not in self._ledger.records:
                raise Refused("not_found")
            return self._ledger.records[slot]

    def records(self):
        """Return at most 64 immutable records from this owner's journal."""
        with self._lock:
            self._check()
            return tuple(self._ledger.records[key] for key in sorted(self._ledger.records))

    def submit(self, slot, condition, *, frame=None):
        _validate_slot(slot)
        if type(condition) is not str or condition not in CONDITIONS:
            raise Refused("invalid_request")
        with self._lock:
            self._check()
            if self._scope is not None:
                self._scope.require(slot, condition)
            if (frame is not None) != bool(self._scope and self._scope.frames):
                raise Refused("forbidden")
            if frame is not None:
                # Reject mismatches before reservation, including for duplicate requests.
                require_pattern(condition, frame)
            existing = self._ledger.records.get(slot)
            if existing is not None:
                if existing.condition != condition:
                    raise Refused("conflict")
                return existing
            if any(row.state in store.UNCERTAIN for row in self._ledger.records.values()):
                raise Refused("reconciliation_required")
            if self._task is not None:
                raise Refused("busy")
            if self._scope is not None and slot != self._scope.first:
                previous = self._ledger.records.get(slot - 1)
                if previous is None or previous.state != "succeeded":
                    raise Refused("forbidden")
            if not _WORKER.acquire(blocking=False):
                raise Refused("busy")
            try:
                if cleanup_uncertain():
                    raise Refused("reconciliation_required")
                deadline = probe_worker.execution_deadline()
                row = store.Record(slot, condition)
                task = Thread(
                    target=self._work, args=(row, frame, deadline), name="fv-synthetic-probe"
                )
                self._cancel.clear()
                self._writer.save(row)
                if probe_worker.expired(deadline):
                    row = replace(row, state="timed_out")
                    self._writer.save(row)
                    return row
                try:
                    task.start()
                except RuntimeError:
                    row = replace(row, state="failed")
                    self._writer.save(row)
                else:
                    # _work cannot charge or finish until submit releases this lock.
                    self._task = task
                return row
            finally:
                if self._task is None:
                    _WORKER.release()

    def _charge(self, slot, deadline):
        with self._lock:
            row = self._ledger.records[slot]
            if (
                self._closing
                or row.state != "reserved"
                or self._cancel.is_set()
                or probe_worker.expired(deadline)
            ):
                return False
            try:
                if self._authorize is not None:
                    self._authorize()
                self._writer.save(replace(row, state="dispatched", charged=1))
            except Refused:
                return False
            except Exception:
                # Deny resume and allow the suspended worker to confirm cleanup.
                self._ledger.available = False
                return False
            return True

    def _run(self, row, frame, deadline):
        args = (frame,) if frame is not None else ()
        return probe_worker.run(
            row.condition,
            self._cancel,
            lambda: self._charge(row.slot, deadline),
            *args,
            deadline=deadline,
        )

    def _work(self, row, frame, deadline):
        try:
            result = self._run(row, frame, deadline)
        except Exception:
            result = None
        if not isinstance(result, probe_worker.Outcome) or not result.cleanup_confirmed:
            _CLEANUP_UNCERTAIN.set()
            result = probe_worker.Outcome("unknown")
        with self._lock:
            try:
                current = self._ledger.records[row.slot]
                if current.state == "cancelling" and result.state != "unknown":
                    result = probe_worker.Outcome("cancelled")
                luma, contrast = result.readings or (None, None)
                self._writer.save(
                    replace(current, state=result.state, luma=luma, contrast=contrast)
                )
            except Exception:
                # A failed final commit may already have reached disk. No retry.
                self._ledger.available = False
            finally:
                self._task = None
                _WORKER.release()

    def cancel(self, slot):
        _validate_slot(slot)
        with self._lock:
            self._check()
            if self._scope is not None:
                self._scope.require(slot)
            row = self._ledger.records.get(slot)
            if row is None:
                raise Refused("not_found")
            if row.state in ("reserved", "dispatched"):
                row = replace(row, state="cancelling")
                self._writer.save(row)
                self._cancel.set()
            return row

    def close(self):
        with self._lock:
            self._closing = True
            self._cancel.set()
            task = self._task
        if task is not None:
            task.join()


@contextmanager
def supervise(path, identity, *, checkpoint=None, scope=None, session=None):
    """Trusted owner only. Hold the original journal open until cleanup is complete."""
    if (checkpoint is not None or scope is not None) and type(scope) is not Scope:
        raise Refused("forbidden")
    # Opening an existing Demo log can itself record an interruption.
    location = Path(path).absolute()
    if (
        isinstance(checkpoint, store.RehearsalSeal)
        or location.parent.name.casefold() == REHEARSAL_DIRECTORY
    ):
        raise Refused("forbidden")
    workbench = isinstance(checkpoint, store.WorkbenchSeals) or (
        location.parent.name == "diagnostics" and location.parent.parent.name == ".factoryvision"
    )

    def authorize():
        try:
            probe_accounts.require(location.parents[2], session, "operator")
        except probe_accounts.Denied:
            raise Refused("forbidden") from None

    if workbench:
        authorize()
    elif session is not None:
        raise Refused("forbidden")
    with store.open_store(path, identity, checkpoint=checkpoint) as ledger:
        if workbench:
            authorize()
        recorder = None
        if session is not None:
            try:
                recorder = probe_activity.Recorder(location.parents[2], session, ledger)
            except probe_accounts.Denied:
                raise probe_activity.Unavailable() from None
        owner = _Supervisor(ledger, scope, authorize if workbench else None, recorder)
        try:
            yield owner
        finally:
            owner.close()
