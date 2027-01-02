"""Offline preparation checks. See docs/protocols/offline-readiness.md."""

import argparse
import json
import sqlite3
import sys

from factoryvision import integration_drill, station_check
from factoryvision.domain import (
    aluminium_evidence,
    dataset_eligibility,
    dataset_sources,
    evidence_review,
)


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        # argparse's default error can repeat private input and paths.
        raise ValueError("Invalid arguments.")


def _arguments(argv):
    parser = _Parser(prog="python -m factoryvision.readiness", allow_abbrev=False)
    commands = parser.add_subparsers(dest="check", required=True)
    for name, description, register in (
        ("evidence", "5F-A Cashew metadata triage", evidence_review),
        ("aluminium", "5F-A.2 aluminium scratch evidence gaps", aluminium_evidence),
    ):
        command = commands.add_parser(
            name, help=description, description=description, allow_abbrev=False
        )
        command.set_defaults(register=register)
        mode = command.add_mutually_exclusive_group()
        mode.add_argument("--template", action="store_true", help="print blank JSON")
        mode.add_argument("--stdin", action="store_true", help="read coded UTF-8 JSON")
    sources = commands.add_parser(
        "sources", help="5K.1.1 public dataset metadata only", allow_abbrev=False
    )
    sources.add_argument(
        "--source",
        action="append",
        choices=dataset_sources.SOURCE_IDS,
        help="Select a registry entry. Repeat for distinct sources. Default: all.",
    )
    eligibility = commands.add_parser(
        "eligibility", help="5K.1.10 public evidence for one study purpose", allow_abbrev=False
    )
    eligibility.add_argument(
        "--source", required=True, choices=dataset_sources.SOURCE_IDS, action="append"
    )
    eligibility.add_argument(
        "--purpose", required=True, choices=dataset_eligibility.PURPOSES, action="append"
    )
    commands.add_parser("integration", help="6B simulated handoffs", allow_abbrev=False)
    station = commands.add_parser("station", help="6C installed app wheel", allow_abbrev=False)
    station.add_argument("--expected", help="separately approved baseline ID (64 lowercase hex)")
    return parser.parse_args(argv)


def main(argv=None):
    code = 0
    try:
        args = _arguments(argv)
        if args.check in ("evidence", "aluminium"):
            register = args.register
            if args.stdin:
                result = register.read_report(sys.stdin.buffer.read(register.MAX_BYTES + 1))
            elif args.template:
                result = register.template()
            else:
                result = register.review(register.template())
        elif args.check == "sources":
            result = dataset_sources.report(args.source)
        elif args.check == "eligibility":
            (source,) = args.source
            (purpose,) = args.purpose
            result = dataset_eligibility.report(source, purpose)
        elif args.check == "integration":
            result = integration_drill.report()
        else:
            result = station_check.report(args.expected)
            if result["installation_status"] not in ("RECORD_MATCHES", "BASELINE_MATCHES"):
                code = 2
    except (ValueError, OSError, sqlite3.Error):
        result = {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False}
        code = 2
    print(json.dumps(result, sort_keys=True, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
