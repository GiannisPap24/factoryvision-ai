"""Prepare, inspect, verify or compare synthetic activity history without starting the app."""

import argparse
import json
import os
from pathlib import Path

from factoryvision import probe_accounts as console
from factoryvision.inference import probe_accounts, probe_activity, probe_client
from factoryvision.inference import probe_audit as audit


def _verify(*, compare=False, session=None):
    """An agreement between records is never permission to repeat a request."""
    check = probe_client.verify_history(compare=compare, session=session)
    report = {
        "schema": "synthetic-probe-comparison-v1" if compare else "synthetic-probe-verification-v1",
        "source": "synthetic",
        "inference_executed": False,
        "retry_authorized": False,
        "workspace_verified": check.status != "unverified",
        "status": check.status,
    }
    if check.status == "unverified":
        # Keep the v1 reason for a prepared file with no bound workspace.
        reason = "evidence_unavailable" if check.reason == "not_started" else check.reason
        return 2, {**report, "reason": reason}
    report.update(
        slot_count=check.slot_count,
        event_count=check.event_count,
        last_event=check.last_event,
    )
    if compare:
        report.update(
            reference_event_count=check.reference_count,
            comparison="exact" if check.reference_count == check.event_count else "extended",
        )
    return (3 if check.status == "unresolved" else 0), report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "action",
        choices=("prepare", "inspect", "verify", "compare"),
        help=(
            "prepare a new external file, inspect it alone, or verify it against the original "
            "workspace and Windows profile. Compare also requires the owner-held copy in "
            "FACTORYVISION_PROBE_REFERENCE_DIR. Run verify or compare from the launch root."
        ),
    )
    args = parser.parse_args()
    session = None
    try:
        root = Path.cwd()
        if probe_accounts.protected(root):
            session = console.sign_in(root)
            role = "administrator" if args.action == "prepare" else "supervisor"
            probe_accounts.require(root, session, role)
        return _run(args, session)
    except (probe_accounts.Denied, OSError, KeyboardInterrupt):
        print(json.dumps({"error": "access_denied", "action": args.action}))
        return 2
    finally:
        probe_accounts.logout(session)


def _run(args, session):
    if args.action in ("verify", "compare"):
        code, result = _verify(compare=args.action == "compare", session=session)
        print(json.dumps(result, indent=2))
        return code
    try:
        directory = Path(os.environ[audit.ENVIRONMENT])
        if args.action == "prepare":
            root = Path.cwd()
            if probe_client._journal(root, None, create=False) is not None:
                raise audit.AuditError()
            audit.prepare(directory, root)
        summary = audit.inspect_log(directory)
        if session is not None and args.action == "inspect":
            probe_activity.record_review(
                Path.cwd(), session, "inspect", "read", events=summary["event_count"]
            )
        print(json.dumps(summary, indent=2))
    except Exception:
        print(json.dumps({"error": "audit_unavailable", "action": args.action}))
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
