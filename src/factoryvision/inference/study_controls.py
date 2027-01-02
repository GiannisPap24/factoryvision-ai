"""Short Windows rehearsal for the steel study. Only the fixed synthetic probes run."""

import os
import threading
import time
from dataclasses import dataclass, replace

from factoryvision.domain import scratch_study
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import training_intake
from factoryvision.robustness import windows_isolation as wi
from factoryvision.robustness.execution_ledger import Case, Outcome

_LIMIT = 16384
_ALLOCATION_MIB = 80
_JOB_MIB = 256
_busy = threading.Lock()
_unconfirmed = threading.Event()


@dataclass(frozen=True)
class _Step:
    name: str
    probe: wi.Probe
    outcome: Outcome
    reason: str
    process_mib: int = 256
    deadline_ms: int = 3000
    cancel_ms: int = 0


_STEPS = (
    _Step("control", wi.Probe.MEMORY, Outcome.SUCCEEDED, "allocation_succeeded"),
    _Step("memory", wi.Probe.MEMORY, Outcome.SUCCEEDED, "allocation_denied", process_mib=64),
    _Step("deadline", wi.Probe.HANG, Outcome.TIMED_OUT, "wall_clock_deadline", deadline_ms=350),
    _Step("cancel", wi.Probe.HANG, Outcome.CANCELLED, "cancelled", cancel_ms=250),
    _Step("recovery", wi.Probe.SUCCESS, Outcome.SUCCEEDED, "completed"),
)


def plan():
    recipe = {
        "schema": "fv-study-controls-v1",
        "scope": "synthetic_windows_probes_only",
        "protocol_sha256": scratch_study.plan()["protocol_sha256"],
        "allocation_mib": _ALLOCATION_MIB,
        "job_mib": _JOB_MIB,
        "steps": [
            {
                "name": s.name,
                "process_mib": s.process_mib,
                "deadline_ms": s.deadline_ms,
                "cancel_ms": s.cancel_ms,
                "expected": s.reason,
            }
            for s in _STEPS
        ],
    }
    return {
        "recipe": recipe,
        "recipe_sha256": fingerprint(recipe),
        "training_allowed": False,
        "deployment_allowed": False,
        "model_loaded": False,
        "data_access_granted": False,
        "study_limits_verified": False,
    }


def _probe(supervisor, case, step):
    limits = wi.Limits(
        job_mib=_JOB_MIB, process_mib=step.process_mib, deadline_seconds=step.deadline_ms / 1000
    )
    if not step.cancel_ms:
        return supervisor.run(case, step.probe, limits=limits)
    signal = threading.Event()
    timer = threading.Timer(step.cancel_ms / 1000, signal.set)
    start = time.monotonic()
    timer.start()
    try:
        result = supervisor.run(case, step.probe, limits=limits, cancel=signal)
    finally:
        timer.cancel()
        timer.join()
    # Include timer startup. Cancellation is scheduled before the supervisor's clock starts.
    return replace(result, elapsed_seconds=time.monotonic() - start)


def _confirmed(result, case, step, index):
    return (
        result.case is case
        and result.outcome is step.outcome
        and result.reason == step.reason
        and result.reserved == result.charged == index
        and result.model_execution == "not_run"
        and result.limits_verified
        and result.assigned
        and result.membership_verified
        and result.resumed
    )


def _validate(row, step):
    if (
        type(row) is not dict
        or row.keys() != {"name", "observed", "elapsed_us", "peak_process_commit_bytes"}
        or row["name"] != step.name
        or row["observed"] != step.reason
        or type(row["elapsed_us"]) is not int
        or not 0 < row["elapsed_us"] < 2**63
        or type(row["peak_process_commit_bytes"]) is not int
        # A peak can include a rejected request. Treat ambiguous measurements as
        # incomplete without inferring that the OS granted the request.
        or not 0 < row["peak_process_commit_bytes"] <= step.process_mib * wi.MIB
        or (step.name == "control" and row["peak_process_commit_bytes"] < _ALLOCATION_MIB * wi.MIB)
        or row["elapsed_us"] < step.cancel_ms * 1000
        or (row["elapsed_us"] >= step.deadline_ms * 1000) != (step.outcome is Outcome.TIMED_OUT)
    ):
        raise ValueError("Unexpected control result.")


def _complete(prepared, observations):
    if type(observations) is not list or len(observations) != len(_STEPS):
        raise ValueError("Incomplete controls.")
    for row, step in zip(observations, _STEPS, strict=True):
        _validate(row, step)
    body = {
        **prepared,
        "status": "REHEARSED",
        "observations": observations,
        "exit_and_cleanup_confirmed": True,
    }
    return {**body, "report_sha256": fingerprint(body)}


def cleanup_unconfirmed():
    return _unconfirmed.is_set()


def run(expected):
    """Stop at the first discrepancy. Never run another job after unverified cleanup."""
    prepared = plan()
    if expected != prepared["recipe_sha256"]:
        raise ValueError("Study plan changed.")

    def stopped(reason, step=None):
        return {**prepared, "status": "STOPPED", "reason": reason, "step": step}

    if os.name != "nt":
        return stopped("windows_required")
    if not _busy.acquire(blocking=False):
        return stopped("busy")
    try:
        if cleanup_unconfirmed():
            return stopped("cleanup_unconfirmed")
        supervisor = wi.SyntheticSupervisor(len(_STEPS))
        observations = []
        for index, (case, step) in enumerate(zip(Case, _STEPS, strict=True), 1):
            try:
                result = _probe(supervisor, case, step)
            except (OSError, RuntimeError, ValueError, MemoryError):
                _unconfirmed.set()
                return stopped("cleanup_unconfirmed", step.name)
            if not (result.exit_confirmed and result.job_empty_confirmed and result.handles_closed):
                _unconfirmed.set()
                return stopped("cleanup_unconfirmed", step.name)
            if not _confirmed(result, case, step, index):
                return stopped("unexpected_result", step.name)
            try:
                row = {
                    "name": step.name,
                    "observed": result.reason,
                    "elapsed_us": round(result.elapsed_seconds * 1_000_000),
                    "peak_process_commit_bytes": result.peak_process_commit,
                }
                _validate(row, step)
            except (ValueError, OverflowError):
                return stopped("incomplete_measurement", step.name)
            observations.append(row)
        return _complete(prepared, observations)
    finally:
        _busy.release()


def verify(stream, expected):
    """Check a record against a separate digest and current recipe. No worker starts."""
    if not training_intake._digest(expected):
        raise ValueError("Expected a separate report digest.")
    report = training_intake.read_document(stream, _LIMIT)
    if type(report) is not dict or report.get("report_sha256") != expected:
        raise ValueError("Unknown record.")
    rebuilt = _complete(plan(), report.get("observations"))
    if canonical(rebuilt) != canonical(report):
        raise ValueError("Control record mismatch.")
    return {
        "status": "RECORD_MATCHES",
        "report_sha256": expected,
        "probes_repeated": False,
        "training_allowed": False,
        "deployment_allowed": False,
        "study_limits_verified": False,
    }
