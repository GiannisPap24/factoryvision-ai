"""Strict local summaries of serial 6A.20 exercises. No runner or file access from reports."""

import hashlib
import json
from dataclasses import asdict, dataclass
from importlib.resources import files

from factoryvision import performance_baseline as baseline
from factoryvision.inference import api_rehearsal

MIB = 1024**2
MAX_BYTES = 48 * 1024
REQUEST_LIMIT_MS = 12000
CHECK, SESSION = "check", "session"
PROFILES = {CHECK: (6, 10), SESSION: (60, 30)}
STOPS = (
    "schedule",
    "budget",
    "request",
    "timeout",
    "worker",
    "cancel",
    "reopen",
    "cleanup",
    "interrupted",
    "station",
)
FORMAT = "factoryvision-synthetic-stability-v1"


class Invalid(ValueError):
    def __init__(self):
        super().__init__("Invalid or incompatible stability report.")


def require(ok):
    if not ok:
        raise Invalid()


def _bytes(value):
    return json.dumps(value, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _version():
    root = files("factoryvision")
    digest = hashlib.sha256()
    for name in (
        "stability.py",
        "inference/stability.py",
        "performance_baseline.py",
        "inference_rehearsal.py",
        "inference/api_rehearsal.py",
        "inference/probe_service.py",
        "inference/probe_worker.py",
        "inference/probe_store.py",
        "probe_api.py",
        "inference/probe_access.py",
        "inference/probe_accounts.py",
        "inference/probe_caller.py",
        "inference/probe_audit.py",
        "inference/probe_activity.py",
        "inference/probe_journal.py",
        "inference/capture_probe.py",
        "inference/input_quality.py",
        "inference/uploads.py",
        "robustness/windows_isolation.py",
        "robustness/cashew_isolated_ipc.py",
    ):
        data = root.joinpath(*name.split("/")).read_bytes().replace(b"\r\n", b"\n")
        digest.update(name.encode("ascii") + b"\0" + hashlib.sha256(data).digest())
    return digest.hexdigest()


def plan(profile):
    require(type(profile) is str and profile in PROFILES)
    count, spacing = PROFILES[profile]
    target = {
        "format": FORMAT,
        "profile": profile,
        "runner_sha256": _version(),
        "diagnostic": api_rehearsal.policy(),
        "cycles": count,
        "slot_ms": spacing * 1000,
        "window_seconds": spacing * count,
        "cancel_slots": list(range(3, count + 1, 6)),
        "limits": {
            "start_delay_ms": 1000,
            "request_ms": REQUEST_LIMIT_MS,
            "p95_request_ms": 5000,
            "cancel_ms": 2000,
            "reopen_ms": 2000,
            "host_growth_bytes": 32 * MIB,
            "failures": 0,
        },
    }
    return dict(target, plan_sha256=hashlib.sha256(_bytes(target)).hexdigest())


@dataclass(frozen=True)
class Cycle:
    number: int
    start_ms: int
    total_ms: int
    state: str
    request_ms: int
    cancel_ms: int | None
    reopen_ms: int
    cpu_ms: int | None
    job_bytes: int | None
    host_bytes: int


def _integer(value, high, low=0):
    require(type(value) is int and low <= value <= high)


def _validate(cycle, number, spec):
    require(type(cycle) is Cycle)
    _integer(cycle.number, number, number)
    start = (number - 1) * spec["slot_ms"]
    _integer(cycle.start_ms, start + spec["limits"]["start_delay_ms"], start)
    _integer(cycle.total_ms, 120000, 1)
    _integer(cycle.request_ms, min(spec["limits"]["request_ms"], cycle.total_ms), 1)
    _integer(cycle.reopen_ms, cycle.total_ms, 1)
    # Durations round up independently to integer milliseconds.
    require(cycle.request_ms + cycle.reopen_ms <= cycle.total_ms + 1)
    if number in spec["cancel_slots"]:
        require(cycle.state == "cancelled" and cycle.cpu_ms is None and cycle.job_bytes is None)
        _integer(cycle.cancel_ms, cycle.request_ms, 1)
    else:
        require(cycle.state == "succeeded" and cycle.cancel_ms is None)
        _integer(cycle.cpu_ms, spec["diagnostic"]["user_cpu_ms"])
        _integer(cycle.job_bytes, spec["diagnostic"]["job_memory_mib"] * MIB, 1)
    _integer(cycle.host_bytes, 2**48, 1)


def violations(rows, spec):
    """Stop serial work on any hard limit. Evaluate aggregate p95 on the final set."""
    if not rows:
        return []
    last = rows[-1]
    limits = spec["limits"]
    flags = []
    if last.start_ms + last.total_ms > last.number * spec["slot_ms"]:
        flags.append("slot")
    if last.reopen_ms > limits["reopen_ms"]:
        flags.append("reopen")
    if last.cancel_ms is not None and last.cancel_ms > limits["cancel_ms"]:
        flags.append("cancel")
    if last.host_bytes - rows[0].host_bytes > limits["host_growth_bytes"]:
        flags.append("host")
    return flags


def _distribution(values):
    # The 5D contract accepts at most 90 observations and values up to 10,000.
    # Work in seconds for request windows including a late terminal reply.
    observed = baseline.distribution([v / 1000 for v in values])
    return {name: round(observed[name] * 1000, 3) for name in ("p50", "p95", "max")}


def summarize(spec, rows, stop=None):
    require(type(rows) is tuple and len(rows) <= spec["cycles"])
    require(stop is None or (type(stop) is str and stop in STOPS))
    flags = []
    for i, cycle in enumerate(rows, 1):
        require(not flags)
        _validate(cycle, i, spec)
        if i > 1:
            require(cycle.start_ms + 1 >= rows[i - 2].start_ms + rows[i - 2].total_ms)
        flags = violations(rows[:i], spec)
    if flags:
        require(stop == "budget")
    elif stop is None:
        require(len(rows) == spec["cycles"])
    else:
        require(stop != "budget" and len(rows) < spec["cycles"])
    measured = [r for r in rows if r.state == "succeeded"]
    timings = [r.request_ms for r in measured]
    stats = _distribution(timings) if timings else None
    if stats and stats["p95"] > spec["limits"]["p95_request_ms"]:
        flags.append("p95")
    half = len(timings) // 2
    return {
        "outcome": "stopped" if stop else "over_budget" if flags else "within_budget",
        "stop": stop,
        "flags": flags,
        "verified_cycles": len(rows),
        "measurements": len(measured),
        "cancellations": len(rows) - len(measured),
        "reopened": len(rows),
        "request_ms": stats,
        "median_shift_ms": round(
            _distribution(timings[-half:])["p50"] - _distribution(timings[:half])["p50"], 3
        )
        if half
        else None,
        "max_cancel_ms": max((r.cancel_ms for r in rows if r.cancel_ms is not None), default=None),
        "max_reopen_ms": max((r.reopen_ms for r in rows), default=None),
        "peak_job_bytes": max((r.job_bytes for r in measured), default=None),
        "max_cpu_ms": max((r.cpu_ms for r in measured), default=None),
        "max_host_bytes": max((r.host_bytes for r in rows), default=None),
        "host_change_bytes": rows[-1].host_bytes - rows[0].host_bytes if rows else None,
    }


def encode(spec, rows, stop=None):
    summary = summarize(spec, rows, stop)
    result = _bytes(
        {
            "plan": spec,
            "source": "synthetic",
            "inference_executed": False,
            "rows": [asdict(row) for row in rows],
            "summary": summary,
        }
    )
    require(len(result) <= MAX_BYTES)
    return result


def review(raw):
    """Accept only a current, exactly reproducible report with no free text or extra fields."""
    require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
    # CLI stdout may have a single trailing line ending.
    data = raw.removesuffix(b"\r\n") if raw.endswith(b"\r\n") else raw.removesuffix(b"\n")
    try:
        submitted = json.loads(data.decode("ascii"))
        spec = plan(submitted["plan"]["profile"])
        source = submitted["rows"]
        require(type(source) is list and len(source) <= spec["cycles"])
        rows = tuple(Cycle(**row) for row in source)
        stop = submitted["summary"]["stop"]
        expected = encode(spec, rows, stop)
        require(data == expected)
    except (TypeError, ValueError, KeyError, OverflowError, RecursionError):
        raise Invalid() from None
    return spec, rows, summarize(spec, rows, stop)
