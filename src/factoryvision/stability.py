"""Opt-in Windows synthetic cycles using the existing 6A.20 listener and job limits."""

import argparse
import json
import sys
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from factoryvision import inference_rehearsal as api
from factoryvision.inference import probe_accounts, probe_service
from factoryvision.inference import stability as report
from factoryvision.robustness import windows_isolation

_MS = 1_000_000


class _Stop(Exception):
    pass


def _check(condition, reason):
    if not condition:
        raise _Stop(reason)


def _elapsed(start):
    return max(1, (time.monotonic_ns() - start + _MS - 1) // _MS)


def _request(channel, owner, cancel):
    code, policy = channel.policy()
    _check(
        code == 200
        and policy
        == {"source": "synthetic", "inference_executed": False, **api.rehearsal.policy()},
        "request",
    )
    start = time.monotonic_ns()
    _check(channel.submit()[0] == 202, "request")
    if cancel:
        cancel_start = time.monotonic_ns()
        _check(channel.cancel()[0] in (200, 202), "cancel")
    while True:
        _check(_elapsed(start) <= report.REQUEST_LIMIT_MS, "timeout")
        code, result = channel.status()
        if code != 202:
            break
        time.sleep(0.025)
    finished = time.monotonic_ns()
    latency = max(1, (finished - start + _MS - 1) // _MS)
    _check(latency <= report.REQUEST_LIMIT_MS, "timeout")
    cancel_ms = max(1, (finished - cancel_start + _MS - 1) // _MS) if cancel else None
    _check(code == 200 and result["request_id"] == channel.receipt.request_id, "request")
    _check(
        not probe_service.cleanup_uncertain() and not result["reconciliation_required"], "cleanup"
    )
    _check(result["state"] != "timed_out", "timeout")
    if cancel:
        _check(result["state"] == "cancelled", "cancel")
    else:
        _check(result["state"] == "succeeded" and result["dispatch_possible"] is True, "worker")
    _check(result["retry_allowed"] is False and channel.submit() == (200, result), "request")
    if cancel:
        return result, latency, cancel_ms, None, None
    _check(owner.usage is not None, "worker")
    return result, latency, None, owner.usage.user_cpu_ms, owner.usage.peak_job_bytes


def _cycle(cancel):
    """One new disposable authority and ledger. Reopen for status, never resubmit on recovery."""
    with TemporaryDirectory(prefix="fv-stability-") as directory:
        root = Path(directory)
        operator, supervisor = api._accounts(root)
        try:
            with api._serve(root, operator, supervisor) as (channel, owner):
                result, latency, cancel_ms, cpu, peak = _request(channel, owner, cancel)
                receipt = channel.receipt
            _check(not probe_service.cleanup_uncertain(), "cleanup")
            start = time.monotonic_ns()
            with api.serve(root, operator, supervisor, previous=receipt) as recovered:
                _check(
                    recovered.endpoint.submit_token is None
                    and recovered.endpoint.cancel_token is None
                    and recovered.status() == (200, result),
                    "reopen",
                )
                recovery = _elapsed(start)
            return result["state"], latency, cancel_ms, recovery, cpu, peak
        finally:
            probe_accounts.logout(operator)
            probe_accounts.logout(supervisor)


def _sample():
    api = windows_isolation._Win32()
    working_set = api.working_set(api.k.GetCurrentProcess())
    _check(working_set > 0, "station")
    return working_set


def run(profile, approved_plan):
    """No listener until the exact plan is explicitly selected. Never extend a failed run."""
    spec = report.plan(profile)
    report.require(type(approved_plan) is str and spec["plan_sha256"] == approved_plan)
    origin = time.monotonic_ns()
    rows = ()
    stop = None
    try:
        for i in range(spec["cycles"]):
            offset = i * spec["slot_ms"]
            due = origin + offset * _MS
            while (remaining := due - time.monotonic_ns()) > 0:
                time.sleep(remaining / 1e9)
            started = time.monotonic_ns()
            start_ms = (started - origin) // _MS
            _check(start_ms <= offset + spec["limits"]["start_delay_ms"], "schedule")
            _check(not probe_service.cleanup_uncertain(), "cleanup")
            fields = _cycle(i + 1 in spec["cancel_slots"])
            host = _sample()
            row = report.Cycle(i + 1, start_ms, _elapsed(started), *fields, host)
            report._validate(row, i + 1, spec)
            rows += (row,)
            if report.violations(rows, spec):
                stop = "budget"
                break
    except _Stop as exc:
        stop = exc.args[0]
    except KeyboardInterrupt:
        stop = "interrupted"
    except Exception:
        # Never include arbitrary transport errors, account details, paths or credentials.
        stop = "station"
    # Teardown joins the worker and can establish uncertainty after an earlier error.
    if stop and len(rows) < spec["cycles"] and probe_service.cleanup_uncertain():
        stop = "cleanup"
    return report.encode(spec, rows, stop)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("profile", choices=tuple(report.PROFILES))
    parser.add_argument("--approved-plan", help="Run the reviewed plan matching this SHA-256.")
    args = parser.parse_args(argv)
    try:
        if args.approved_plan is None:
            print(json.dumps(report.plan(args.profile), indent=2, sort_keys=True))
            return 0
        data = run(args.profile, args.approved_plan)
        _, _, summary = report.review(data)
        print(data.decode("ascii"))
        return 0 if summary["outcome"] == "within_budget" else 1
    except Exception:
        print("Stability check unavailable. Verify the plan and installation.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
