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
    training_sources,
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
    training = commands.add_parser(
        "training", help="5K.2 source plan or offline inventory check", allow_abbrev=False
    )
    training.add_argument("--source", choices=training_sources.SOURCE_IDS, action="append")
    training.add_argument("--example", action="append")
    training.add_argument("--inventory-stdin", action="store_true")
    training.add_argument("--expected-sha256", action="append")
    custody = commands.add_parser(
        "custody", help="Compare coded receipts and paired declarations", allow_abbrev=False
    )
    custody.add_argument(
        "--source", required=True, choices=training_sources.RECEIVABLE, action="append"
    )
    custody.add_argument("--archive-sha256", required=True, action="append")
    custody.add_argument("--receipt-sha256", required=True, action="append")
    custody.add_argument("--retain-days", type=int, required=True, action="append")
    custody.add_argument("--stdin", required=True, action="store_true")
    study = commands.add_parser(
        "scratch-study", help="Steel development draft or coded preflight", allow_abbrev=False
    )
    study.add_argument("--stdin", action="count")
    for field in ("archive", "receipt", "screen"):
        study.add_argument(f"--{field}-sha256", action="append")
    study.add_argument("--retain-days", type=int, action="append")
    controls = commands.add_parser(
        "study-controls", help="Rehearse synthetic Windows stop controls", allow_abbrev=False
    )
    action = controls.add_mutually_exclusive_group()
    action.add_argument("--run-recipe", action="append", help="Reviewed recipe SHA-256")
    action.add_argument("--verify-stdin", action="append", help="Separate report SHA-256")
    overlap = commands.add_parser(
        "overlap", help="Compare two coded inventories only", allow_abbrev=False
    )
    for source in training_sources.RECEIVABLE:
        for field in ("archive", "receipt"):
            overlap.add_argument(f"--{source}-{field}", required=True, action="append")
    overlap.add_argument("--stdin", required=True, action="store_true")
    benchmark = commands.add_parser(
        "benchmark", help="Rehearse generated CPU preprocessing", allow_abbrev=False
    )
    benchmark.add_argument(
        "--source", choices=training_sources.RECEIVABLE, required=True, action="append"
    )
    experiment = benchmark.add_mutually_exclusive_group()
    experiment.add_argument("--run-recipe", action="append", help="Exact recipe SHA-256")
    experiment.add_argument(
        "--verify-stdin", action="append", help="Separately held report SHA-256"
    )
    from factoryvision.domain import experiment_lab as shapes

    lab = commands.add_parser(
        "lab", help="Generated geometry or CPU batch rehearsals only", allow_abbrev=False
    )
    operation = lab.add_mutually_exclusive_group()
    operation.add_argument("--strategy", choices=("all", *shapes.STRATEGIES), action="append")
    operation.add_argument("--batches", choices=training_sources.RECEIVABLE, action="append")
    operation.add_argument("--review", action="count", help="Compare nine generated shape settings")
    lab.add_argument("--verify-stdin", action="append", help="Separate report SHA-256")
    lab.add_argument("--budget", type=int, choices=shapes.BUDGETS, action="append")
    foundation = commands.add_parser(
        "foundation", help="5K.2 generated manifest and optional CPU check", allow_abbrev=False
    )
    foundation.add_argument(
        "--source", required=True, choices=training_sources.RECEIVABLE, action="append"
    )
    foundation.add_argument("--case", action="append")
    foundation.add_argument("--expected-sha256", action="append")
    foundation.add_argument("--cpu-check", action="store_true")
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
        elif args.check == "study-controls":
            from factoryvision.inference import study_controls

            if args.run_recipe:
                (digest,) = args.run_recipe
                result = study_controls.run(digest)
                if result["status"] != "REHEARSED":
                    code = 2
            elif args.verify_stdin:
                (digest,) = args.verify_stdin
                result = study_controls.verify(sys.stdin.buffer, digest)
            else:
                result = study_controls.plan()
        elif args.check == "scratch-study":
            from factoryvision.domain import scratch_study
            from factoryvision.inference import scratch_study as review

            anchors = (
                args.archive_sha256,
                args.receipt_sha256,
                args.screen_sha256,
                args.retain_days,
            )
            if args.stdin:
                if args.stdin != 1 or not all(values and len(values) == 1 for values in anchors):
                    raise ValueError("Missing or repeated comparison.")
                result = review.audit(sys.stdin.buffer, *(values[0] for values in anchors))
                if result["status"] != "REVIEW_REQUIRED":
                    code = 2
            elif any(anchors):
                raise ValueError("Expected declarations.")
            else:
                result = scratch_study.plan()
        elif args.check == "custody":
            from factoryvision.inference import training_custody

            (key,) = args.source
            (archive,) = args.archive_sha256
            (receipt,) = args.receipt_sha256
            (days,) = args.retain_days
            result = training_custody.audit(sys.stdin.buffer, key, archive, receipt, days)
            if result["status"] != "REVIEW_REQUIRED":
                code = 2
        elif args.check == "overlap":
            from factoryvision.inference import training_overlap

            (first,) = args.cr7_det_archive
            (a,) = args.cr7_det_receipt
            (second,) = args.synthetic_metal_archive
            (b,) = args.synthetic_metal_receipt
            result = training_overlap.audit(
                sys.stdin.buffer,
                {training_sources.CR7: (first, a), training_sources.SYNTH: (second, b)},
            )
            if result["status"] != "REVIEW_REQUIRED":
                code = 2
        elif args.check == "lab":
            from factoryvision.inference import experiment_lab

            if not args.strategy and args.budget:
                raise ValueError("Only a new shape search accepts a budget.")
            (profile,) = args.batches or [None]
            if args.review:
                from factoryvision.inference import experiment_review

                if args.review != 1:
                    raise ValueError("Choose one review.")
                if args.verify_stdin:
                    (digest,) = args.verify_stdin
                    result = experiment_review.verify(sys.stdin.buffer, digest)
                else:
                    result = experiment_review.build({}, complete=True)
            elif args.verify_stdin:
                if args.strategy:
                    raise ValueError("Verification uses the recorded strategy.")
                (digest,) = args.verify_stdin
                result = experiment_lab.verify(sys.stdin.buffer, digest, batches=profile)
            elif profile:
                from factoryvision.inference import training_benchmark

                result = training_benchmark.rehearse_epochs(profile)
            elif args.strategy:
                (strategy,) = args.strategy
                (budget,) = args.budget or [15]
                result = experiment_lab.run(strategy, budget)
            else:
                raise ValueError("Choose a rehearsal.")
        elif args.check == "benchmark":
            from factoryvision.inference import training_benchmark as benchmark

            (key,) = args.source
            if args.run_recipe:
                (digest,) = args.run_recipe
                result = benchmark.run(key, digest)
                if result["status"] != "MEASURED":
                    code = 2
            elif args.verify_stdin:
                (digest,) = args.verify_stdin
                result = benchmark.verify(sys.stdin.buffer, key, digest)
            else:
                result = benchmark.plan(key)
        elif args.check == "foundation":
            from factoryvision.inference import training_cpu, training_dataset

            (key,) = args.source
            (case,) = args.case or ["baseline"]
            (digest,) = args.expected_sha256 or [None]
            result = training_dataset.reproduce(key, case, digest)
            if result["manifest"]["status"] == "HOLD":
                code = 2
            elif args.cpu_check:
                result["cpu"] = training_cpu.check(key, result["manifest_sha256"])
                if result["cpu"]["status"] != "REPRODUCED":
                    code = 2
        elif args.check == "training":
            from factoryvision.inference import training_intake, training_overlap

            if args.inventory_stdin:
                if args.example or not args.source or not args.expected_sha256:
                    raise ValueError("Incomplete request.")
                (key,) = args.source
                (expected,) = args.expected_sha256
                result = training_intake.audit(sys.stdin.buffer, key, expected)
                if result["result"] == "HOLD":
                    code = 2
            elif args.expected_sha256 or (args.source and args.example):
                raise ValueError("Invalid request.")
            elif args.example:
                (case,) = args.example
                result = (
                    training_overlap.rehearse(case)
                    if case in training_overlap.CASES
                    else training_intake.rehearse(case)
                )
            elif args.source:
                (key,) = args.source
                result = training_sources.plan(key)
            else:
                result = [training_sources.plan(key) for key in training_sources.SOURCE_IDS]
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
