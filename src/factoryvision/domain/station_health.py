"""6C. Monitor comparable aggregate workload windows. Never score a model."""

import json
import re

MAX_BYTES = 48 * 1024
MAX_WINDOWS = 168
_LIMITS = ("minimum_requests", "max_failure_bps", "late_after_ms", "max_late_bps")
_FIELDS = ("sequence", "completed", "failed", "interrupted", "unknown", "late")


def template():
    return {
        "schema": "station-windows-v1",
        "build_id": None,
        "window_minutes": None,
        "limits": dict.fromkeys(_LIMITS),
        "windows": [dict.fromkeys(_FIELDS)],
    }


def _require(ok):
    if not ok:
        raise ValueError("Invalid aggregate monitoring record.")


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _integer(value, low, high):
    return type(value) is int and low <= value <= high


def _fields(row, keys):
    _require(type(row) is dict and row.keys() == set(keys))


def _validate(document):
    _fields(document, template())
    _require(document["schema"] == "station-windows-v1")
    build = document["build_id"]
    _require(type(build) is str and re.fullmatch("[0-9a-f]{64}", build))
    _require(_integer(document["window_minutes"], 1, 1440))
    limits = document["limits"]
    _fields(limits, _LIMITS)
    _require(_integer(limits["minimum_requests"], 1, 10**6))
    _require(_integer(limits["late_after_ms"], 1, 86_400_000))
    _require(_integer(limits["max_failure_bps"], 0, 10000))
    _require(_integer(limits["max_late_bps"], 0, 10000))
    series = document["windows"]
    _require(type(series) is list and 1 <= len(series) <= MAX_WINDOWS)
    for position, row in enumerate(series, 1):
        _fields(row, _FIELDS)
        _require(all(_integer(x, 0, 10**6) for x in row.values()))
        _require(row["sequence"] == position and row["late"] <= row["completed"])
        _require(_total(row) <= 10**6)


def _total(row):
    return sum(row[key] for key in ("completed", "failed", "interrupted", "unknown"))


def _alerts(row, limits):
    total = _total(row)
    if row["unknown"]:
        yield "unresolved_requests"
    if row["interrupted"]:
        yield "interruption"
    if total < limits["minimum_requests"] or not row["completed"]:
        yield "insufficient_volume"
    if row["failed"] * 10000 > total * limits["max_failure_bps"]:
        yield "failure_rate"
    if row["late"] * 10000 > row["completed"] * limits["max_late_bps"]:
        yield "slow_completions"


def _ratio(n, d):
    return round(10000 * n / d, 2) if d else None


def _summary(row):
    return {
        "requests": _total(row),
        "failure_bps": _ratio(row["failed"], _total(row)),
        "late_bps": _ratio(row["late"], row["completed"]),
    }


def check(raw, station):
    _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except RecursionError:
        raise ValueError("Invalid monitoring record.") from None
    _validate(data)
    series = data["windows"]
    issues = {}
    if (
        station["installation_status"] != "BASELINE_MATCHES"
        or station["baseline_id"] != data["build_id"]
    ):
        issues["build_unconfirmed"] = None
    for row in series:
        for reason in _alerts(row, data["limits"]):
            issues.setdefault(reason, row["sequence"])
    if issues.keys() & {"build_unconfirmed", "unresolved_requests", "interruption"}:
        state = "HOLD"
    elif issues.keys() & {"failure_rate", "slow_completions"}:
        state = "INVESTIGATE"
    elif issues:
        state = "INCOMPLETE"
    else:
        state = "WITHIN_SUBMITTED_LIMITS"
    return {
        "schema": "station-health-v1",
        "status": state,
        "first_occurrence": issues,
        "windows": len(series),
        "window_minutes": data["window_minutes"],
        "limits": data["limits"],
        "first": _summary(series[0]),
        "latest": _summary(series[-1]),
        "observations_authenticated": False,
        "model_drift_assessed": False,
        "deployment_allowed": False,
    }
