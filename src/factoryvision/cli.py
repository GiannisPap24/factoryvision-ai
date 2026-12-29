"""Offline validation command; no implicit network access or output files."""

import argparse
import json
import sqlite3
import sys
from dataclasses import asdict
from pathlib import Path

from factoryvision.config import ValidationSettings
from factoryvision.data.filesystem import validate_files
from factoryvision.data.manifest import load_manifest, manifest_sha256
from factoryvision.domain.errors import ContractError


def _check_input(use_demo: bool, sharpness: bool) -> int:
    from factoryvision.inference.input_quality import describe_input
    from factoryvision.inference.uploads import MAX_BYTES, InputRejected

    report = {
        "schema": "input-quality-v2" if sharpness else "input-quality-v1",
        "source": "synthetic_demo" if use_demo else "stdin",
        "inference_executed": False,
    }
    try:
        if use_demo:
            from factoryvision.demo import build_demo

            payload = build_demo().images[0]
        else:
            payload = sys.stdin.buffer.read(MAX_BYTES + 1)
        measurements = describe_input(payload, sharpness=sharpness)
    except (InputRejected, OSError) as exc:
        reason = str(exc) if isinstance(exc, InputRejected) else "Cannot read the input stream."
        print(json.dumps({**report, "accepted": False, "error": reason}, sort_keys=True))
        return 2
    print(json.dumps({**report, "accepted": True, **measurements}, sort_keys=True))
    return 0


def _capture_probe(args) -> int:
    from factoryvision.inference import probe_journal

    report = {"schema": "capture-probe-v1", "source": "synthetic", "inference_executed": False}
    try:
        if args.action == "init":
            report.update(state="created", journal_id=probe_journal.initialize(args.journal))
        else:
            record = probe_journal.request(
                args.journal, args.journal_id, args.slot, getattr(args, "condition", None)
            )
            report.update(journal_id=args.journal_id, **record)
    except FileExistsError:
        report.update(state="error", error="Initialization requires a new file.")
    except probe_journal.JournalError as exc:
        report.update(state="error", error=str(exc))
    except (OSError, sqlite3.Error):
        report.update(
            state="error",
            error="Journal unavailable. Check the original journal and request status.",
        )
    print(json.dumps(report, sort_keys=True))
    return (
        2
        if report["state"] == "error" or (args.action == "run" and report["state"] != "succeeded")
        else 0
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="factoryvision")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser(
        "validate-manifest", help="Validate a metadata manifest offline."
    )
    validate.add_argument("manifest", type=Path)
    validate.add_argument(
        "--dataset-root", type=Path, help="Also resolve existing image/mask files."
    )
    validate.add_argument("--json", action="store_true", dest="json_output")
    quality = commands.add_parser("check-input", help="Measure the brightness of a JPEG or PNG.")
    quality.add_argument("--sharpness", action="store_true", help="Also measure RMS edge contrast.")
    source = quality.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--stdin", action="store_true", help="Read one encoded image as binary stdin."
    )
    source.add_argument("--demo", action="store_true", help="Measure a built-in synthetic image.")
    probe = commands.add_parser("capture-probe", help="Run repeat-safe synthetic capture checks.")
    probe.add_argument("--journal", type=Path, required=True, help="Local probe journal file.")
    actions = probe.add_subparsers(dest="action", required=True)
    actions.add_parser("init", help="Create a new journal and print its identity.")
    run = actions.add_parser("run", help="Submit a fixed synthetic condition.")
    status = actions.add_parser("status", help="Read the outcome of an existing request.")
    for action in (run, status):
        action.add_argument("journal_id", help="Identity returned by init.")
        action.add_argument("slot", type=int, help="Request number from 1 to 64.")
    run.add_argument("condition", help="reference, dim, bright, defocus or horizontal_motion")
    args = parser.parse_args(argv)
    if args.command == "check-input":
        return _check_input(args.demo, args.sharpness)
    if args.command == "capture-probe":
        return _capture_probe(args)
    try:
        settings = ValidationSettings(
            dataset_root=args.dataset_root.absolute() if args.dataset_root is not None else None
        )
        manifest = load_manifest(args.manifest, settings)
        if settings.dataset_root is not None:
            validate_files(manifest, settings.dataset_root)
        result = {
            "valid": True,
            "samples": len(manifest.samples),
            "manifest_sha256": manifest_sha256(manifest),
            "files_checked": settings.dataset_root is not None,
        }
        exit_code = 0
    except ContractError as exc:
        result = {"valid": False, "errors": [asdict(issue) for issue in exc.issues]}
        exit_code = 2
    if args.json_output:
        print(json.dumps(result, sort_keys=True))
    elif exit_code == 0:
        print(
            f"Valid manifest: {result['samples']} samples; files_checked={result['files_checked']}"
        )
    else:
        for issue in result["errors"]:
            print(f"{issue['code']} [{issue['field']}]: {issue['message']}")
    return exit_code
