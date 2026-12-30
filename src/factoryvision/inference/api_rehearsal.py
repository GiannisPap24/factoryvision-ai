"""Server-owned, single-use synthetic rehearsal for the 6A.20 API design."""

import hashlib
import json
import math
import re
import secrets
from contextlib import contextmanager
from dataclasses import dataclass, field, replace
from importlib.resources import files
from pathlib import Path

from factoryvision.inference import capture_probe
from factoryvision.inference import probe_accounts as accounts
from factoryvision.inference import probe_service as service
from factoryvision.inference import probe_store as store
from factoryvision.inference import probe_worker as worker
from factoryvision.inference.probe_journal import checked_local_path

_INPUT = "reference-v1"
_ARTIFACT = "capture-v1"
_PROFILE = "cpu-v1"
_FRAME_SHA = "05bb00ad9c15f7ee6402ef1acf5c9e9e920818a1a96997dca6760557a6cfd39c"
# Pin the existing diagnostic child program. There is no model resolver in this path.
# Fixed package sources imported by the diagnostic child. Normalize checkout newlines.
_IMPLEMENTATION = (
    "capture_probe.py",
    "input_quality.py",
    "uploads.py",
    "protected_inputs.json",
    "metalparts_protected_inputs.json",
)
_ARTIFACT_SHA = "a0830217df894ce03ea4762df6dc8d10317bd320b24fda2f36cabc8d7a4b8250"
# There are 31 transitions of magnitude 128 for every 255 neighbouring pairs.
_REFERENCE = (128.0, 128.0 * math.sqrt(31 / 255))
DIRECTORY = Path(".factoryvision") / service.REHEARSAL_DIRECTORY
JOURNAL = DIRECTORY / "request.sqlite3"
SEAL = DIRECTORY.parent / "inference-rehearsal-v1.sqlite3-seal"


def _require(ok):
    if not ok:
        raise service.Refused("forbidden")


@dataclass(frozen=True, slots=True)
class Receipt:
    """Retained by the trusted owner. The HTTP client never gets the binding."""

    request_id: str
    binding: str = field(repr=False)

    def request(self):
        return {
            "request_id": self.request_id,
            "input": _INPUT,
            "artifact": _ARTIFACT,
            "profile": _PROFILE,
        }


def policy():
    """Only these public contract fields can leave the authenticated listener."""
    return {
        "protocol": "inference-rehearsal-v1",
        "real_inputs_allowed": False,
        "input_sha256": _FRAME_SHA,
        "artifact_kind": "synthetic_measurement_program",
        "artifact_sha256": _ARTIFACT_SHA,
        "trained_models_allowed": False,
        "input": _INPUT,
        "artifact": _ARTIFACT,
        "profile": _PROFILE,
        "max_requests": 1,
        "max_workers": 1,
        "queue_capacity": 0,
        "max_frame_bytes": 2048,
        "max_pixels": 65536,
        "process_memory_mib": 256,
        "job_memory_mib": 256,
        "user_cpu_ms": 2000,
        "execution_ms": 5000,
        "retry_allowed": False,
    }


def _artifact_digest():
    digest = hashlib.sha256(worker._CHILD.encode("ascii"))
    for name in _IMPLEMENTATION:
        with files(__package__).joinpath(name).open("rb") as file:
            data = file.read(262145)
        _require(len(data) <= 262144)
        digest.update(hashlib.sha256(data.replace(b"\r\n", b"\n")).digest())
    return digest.hexdigest()


def _approved_frame():
    limits = worker._LIMITS
    spec = policy()
    _require(
        limits.process_mib == spec["process_memory_mib"]
        and limits.job_mib == spec["job_memory_mib"]
        and limits.deadline_seconds * 1000 == spec["execution_ms"]
        and spec["user_cpu_ms"] == worker.REHEARSAL_CPU_MS
        and _artifact_digest() == _ARTIFACT_SHA
    )
    frame = capture_probe.pattern_png("reference")
    # The pinned 256 x 256 PNG is generated locally. No untrusted bytes are decoded.
    _require(
        type(frame) is bytes
        and 0 < len(frame) <= spec["max_frame_bytes"]
        and hashlib.sha256(frame).hexdigest() == _FRAME_SHA
    )
    return frame


def _principals(root, operator, supervisor):
    """Both credentials must still belong to separate active diagnostics accounts."""
    try:
        with accounts._database(root) as db:
            sender = accounts._grant(db, root, operator)
            reviewer = accounts._grant(db, root, supervisor)
            _require(
                sender.role == "operator"
                and reviewer.role == "supervisor"
                and sender.alias != reviewer.alias
            )
            return [(grant.alias, grant.role, grant.salt.hex()) for grant in (sender, reviewer)]
    except accounts.Denied:
        raise service.Refused("forbidden") from None


def _receipt(ledger, principals):
    material = [ledger.identity, ledger.binding, principals, _FRAME_SHA, _ARTIFACT_SHA, policy()]
    binding = hashlib.sha256(json.dumps(material, sort_keys=True).encode("ascii")).hexdigest()
    return Receipt(ledger.identity, binding)


class _Rehearsal(service._Supervisor):
    """Share capacity, durable charge, cancellation and interruption with the probe API."""

    def __init__(self, ledger, receipt, authorize, recovery):
        self.receipt = receipt
        self._credentials = authorize
        self.access = None
        self.usage = None
        self._deadline = None
        scope = service.Scope() if recovery else service.Scope(1, ("reference",), frames=True)
        super().__init__(ledger, scope, self._check_access, recorder=self)

    def _check_access(self):
        _require(self.access is not None and self.access.active())
        self._credentials()

    def save(self, row):
        # The supervisor calls this while holding its cancellation/completion lock.
        if row.state == "succeeded":
            try:
                self._check_access()
            except service.Refused:
                row = replace(row, state="cancelled", luma=None, contrast=None)
            if row.state == "succeeded" and worker.expired(self._deadline):
                row = replace(row, state="timed_out", luma=None, contrast=None)
        self._ledger.save(row)

    def _run(self, row, frame, deadline):
        self._deadline = deadline

        def charge():
            try:
                _require(_approved_frame() == frame)
            except service.Refused:
                return False
            if not self._charge(row.slot, deadline):
                return False
            # A slow durable charge can outlive a permission. Keep the charge
            # even if the suspended worker can no longer be allowed to resume.
            try:
                _require(_approved_frame() == frame)
                self._check_access()
            except (service.Refused, OSError):
                return False
            return True

        result = worker.run(
            row.condition, self._cancel, charge, frame, deadline=deadline, rehearsal=True
        )
        if result.state == "succeeded" and result.cleanup_confirmed:
            if result.readings != _REFERENCE:
                return worker.Outcome("failed")
            if not (
                type(result.usage) is worker.Usage
                and type(result.usage.user_cpu_ms) is int
                and 0 <= result.usage.user_cpu_ms <= worker.REHEARSAL_CPU_MS
                and type(result.usage.peak_job_bytes) is int
                and 0 < result.usage.peak_job_bytes <= worker._LIMITS.job_mib * 1024**2
            ):
                return worker.Outcome("unknown")
            self.usage = result.usage
        return result

    def request(self, data):
        expected = self.receipt.request()
        if (
            type(data) is not dict
            or set(data) != set(expected)
            or any(type(value) is not str for value in data.values())
        ):
            raise service.Refused("invalid_request")
        _require(data == expected)
        return self.submit(1, "reference", frame=_approved_frame())

    def read(self, identifier, *, cancel=False):
        _require(identifier == self.receipt.request_id)
        return self.cancel(1) if cancel else self.status(1)

    def describe(self):
        with self._lock:
            self._check()
            return policy()


@contextmanager
def supervise(root, operator, supervisor, *, previous=None):
    """A fresh journal permits one action. All reopens are status only, even when empty."""
    root = checked_local_path(Path(root))
    principals = _principals(root, operator, supervisor)
    _approved_frame()
    path = checked_local_path(root / JOURNAL)
    checkpoint = store.RehearsalSeal(checked_local_path(root / SEAL))
    if previous is None:
        if service.cleanup_uncertain():
            raise service.Refused("reconciliation_required")
        # No fallback to a new journal after a missing or ambiguous previous attempt.
        try:
            if checkpoint.path.exists():
                raise service.Refused("reconciliation_required")
            path.parent.mkdir(mode=0o700, exist_ok=False)
        except FileExistsError:
            raise service.Refused("reconciliation_required") from None
        identity = store.initialize(path, checkpoint=checkpoint)
    else:
        _require(
            type(previous) is Receipt
            and type(previous.request_id) is str
            and re.fullmatch("[0-9a-f]{32}", previous.request_id)
            and type(previous.binding) is str
            and re.fullmatch("[0-9a-f]{64}", previous.binding)
        )
        identity = previous.request_id
    with store.open_store(path, identity, checkpoint=checkpoint) as ledger:
        receipt = _receipt(ledger, principals)
        if previous is not None:
            _require(secrets.compare_digest(receipt.binding, previous.binding))
        if ledger.records and (
            previous is None
            or set(ledger.records) != {1}
            or ledger.records[1].condition != "reference"
            or (
                ledger.records[1].state == "succeeded"
                and (ledger.records[1].luma, ledger.records[1].contrast) != _REFERENCE
            )
        ):
            raise store.Unavailable()

        def authorize():
            _require(_principals(root, operator, supervisor) == principals)

        authorize()
        owner = _Rehearsal(ledger, receipt, authorize, previous is not None)
        try:
            yield owner
        finally:
            owner.close()
