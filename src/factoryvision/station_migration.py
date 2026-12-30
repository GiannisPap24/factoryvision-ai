"""Rehearse FactoryVision transfer on two Windows PCs using generated data only."""

import argparse
import secrets
import sys
from pathlib import Path

from factoryvision import inspection_accounts as console
from factoryvision import inspection_backup
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import station_migration as migration
from factoryvision.inference.inspection_vault import Denied, check
from factoryvision.inference.visual_store import utc


def _password(alias, new):
    label = "New " if new else ""
    secret = console._secret(f"{label}{alias} password (15-128 characters): ")
    if new:
        check(secret == console._secret("Confirm password: "))
    return secret


def _run(args):
    print("SYNTHETIC ONLY. Keep the app closed. Use a private, unrecorded console.")
    print("Never replace a live station. Keep the recovery key separate from the file.")
    if args.action == "prepare":
        print("Create a disposable source with one generated, reviewed training part.")
        check(input("Type PREPARE: ") == "PREPARE")
        key = secrets.token_bytes(32)
        print("One-time recovery key:", key.hex())
        check(secrets.compare_digest(inspection_backup._key(), key))
        receipt = migration.prepare(args.station, args.file, key, confirmed=True)
        print("Synthetic copy created. No destination has been verified.")
        print("Record the transfer ID independently. Move only the encrypted file.")
    else:
        transfer = input("Independently recorded transfer ID: ").strip().lower()
        key = inspection_backup._key()
        new = args.action == "receive"
        if new:
            print("Choose distinct new passwords for the two synthetic accounts.")
        else:
            destination = input("Destination ID from receipt: ").strip().lower()
            print("Confirm custody, both recorded IDs and a fresh start of the destination.")
            print("A successful check enables only drill-admin and drill-reader.")
        admin = _password("drill-admin", new)
        reader = _password("drill-reader", new)
        check(input(f"Type {args.action.upper()}: ") == args.action.upper())
        if new:
            receipt = migration.receive(
                args.station, args.file, key, transfer, admin, reader, confirmed=True
            )
            print("Received and locked. Record the destination ID. Restart before handover.")
        else:
            receipt = migration.handover(
                args.station, args.file, key, transfer, destination, admin, reader, confirmed=True
            )
            print("Synthetic handover checked. Roles, crop, product link and audit verified.")
            print("Confirm separate physical computers independently. Do not retire the source.")
    print("Build ID:", receipt.build)
    print("File SHA-256:", receipt.fingerprint)
    print("Source events:", receipt.source_events)
    print("Dispose of all drill material by:", utc(receipt.deadline))
    print("Transfer ID:", receipt.transfer)
    if receipt.destination:
        print("Destination ID:", receipt.destination)
    if receipt.handover:
        print("Handover receipt:", receipt.handover)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("prepare", "receive", "handover"))
    parser.add_argument(
        "--station",
        type=Path,
        required=True,
        help="New private local directory, or the received station for handover",
    )
    parser.add_argument(
        "--file", type=Path, required=True, help="Absolute local .fvi5 path in a separate directory"
    )
    args = parser.parse_args()
    try:
        check(sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty())
        _run(args)
        return 0
    except (
        backup.Unavailable,
        Denied,
        EOFError,
        OSError,
        KeyboardInterrupt,
        ValueError,
        ImportError,
    ):
        print(
            "No handover confirmed. Keep the station offline. Check the build, IDs, key, "
            "credentials, dates and paths. Retry handover with its original receipt. "
            "Use new paths for an interrupted creation or receipt.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
