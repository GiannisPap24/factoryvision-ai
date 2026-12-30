"""Offline maintenance tools for trusted local operators. No live station writes."""

import argparse
import json
import sqlite3
import sys

from factoryvision import (
    handoff_restart,
    release_pair,
    runtime_notices,
    station_check,
    supervisor_drill,
    update_drill,
)
from factoryvision.domain import incident_brief, station_health


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("Invalid maintenance arguments.")


def _parse(argv):
    parser = _Parser(prog="python -m factoryvision.maintenance", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("compare", "update-drill", "verify"):
        pair = commands.add_parser(
            name, help="check previous.whl and candidate.whl", allow_abbrev=False
        )
        pair.add_argument("--previous", required=True, help="previous wheel SHA-256")
        pair.add_argument("--candidate", required=True, help="candidate wheel SHA-256")
        if name == "verify":
            pair.add_argument("--target", choices=("previous", "candidate"), required=True)
    health = commands.add_parser("health", help="aggregate windows over stdin", allow_abbrev=False)
    mode = health.add_mutually_exclusive_group(required=True)
    mode.add_argument("--template", action="store_true")
    mode.add_argument("--expected", help="independently retained station baseline ID")
    health.add_argument("--brief", choices=("el", "en"), help="minimal Markdown instead of JSON")
    commands.add_parser(
        "restart", help="stop a synthetic sender at three boundaries", allow_abbrev=False
    )
    commands.add_parser(
        "supervisor", help="exercise five synthetic supervisor exits", allow_abbrev=False
    )
    commands.add_parser(
        "notices",
        help="check the Windows runtime metadata and notice inventory",
        allow_abbrev=False,
    )
    custody = commands.add_parser("custody", help="proposal JSON over stdin", allow_abbrev=False)
    custody.add_argument("--expected", required=True, help="expected proposal version")
    custody.add_argument("--parent", help="required for every revision after the first")
    return parser.parse_args(argv)


def _run(args):
    match args.command:
        case "compare" | "update-drill" | "verify":
            pair = release_pair.load(args.previous, args.candidate)
            if args.command == "verify":
                result = release_pair.verify(*pair, args.target)
                return result, result["status"] == "BASELINE_MATCHES"
            if args.command == "compare":
                result = release_pair.compare(*pair)
                return result, result["status"] == "REVIEW_REQUIRED"
            return update_drill.report(*pair), True
        case "restart":
            return handoff_restart.report(), True
        case "supervisor":
            return supervisor_drill.report(), True
        case "notices":
            result = runtime_notices.report()
            return result, result["status"] == "INVENTORY_MATCH"
        case "health":
            if args.template:
                if args.brief:
                    raise ValueError("No health observations.")
                return station_health.template(), True
            station = station_check.report(args.expected)
            raw = sys.stdin.buffer.read(station_health.MAX_BYTES + 1)
            result = station_health.check(raw, station)
            ok = result["status"] == "WITHIN_SUBMITTED_LIMITS"
            return (incident_brief.render(result, args.brief) if args.brief else result), ok
        case "custody":
            from factoryvision import proposal_check

            # PowerShell adds a line ending when piping a canonical manifest.
            raw = sys.stdin.buffer.read(proposal_check.MAX_MANIFEST + 3)
            raw = raw.removesuffix(b"\r\n") if raw.endswith(b"\r\n") else raw.removesuffix(b"\n")
            result = proposal_check.report(raw, args.expected, args.parent)
            return result, result["status"] == "RECEIPTS_MATCH"
        case _:
            raise ValueError("Unknown command.")


def main(argv=None):
    try:
        result, ok = _run(_parse(argv))
    except (ValueError, OSError, EOFError, sqlite3.Error, RuntimeError):
        result = {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False}
        ok = False
    if isinstance(result, str):
        sys.stdout.buffer.write((result + "\n").encode("utf-8"))
    else:
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
