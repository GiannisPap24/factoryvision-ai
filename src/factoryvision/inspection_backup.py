"""Offline 5G inspection backup, verification and isolated Windows recovery."""

import argparse
import secrets
import sys
from pathlib import Path

from factoryvision import inspection_accounts as console
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import recovery_status
from factoryvision.inference.inspection_vault import check
from factoryvision.inference.visual_store import utc


def _key():
    value = console._secret("Recovery key (64 hex characters): ")
    check(len(value) == 64)
    key = bytes.fromhex(value)
    check(len(key) == 32)
    return key


def _create(path):
    print("Stop the inspection app. Use a private, unrecorded console and separate key storage.")
    print("Two normal station sign-ins update the login audit and attempt counters.")
    check(input("Authorized to retain all current inspection records? Type CREATE: ") == "CREATE")
    root = Path.cwd()
    admin = supervisor = None
    try:
        print("Inspection administrator")
        admin = console.sign_in(root)
        check(access.identity(root, admin)[1] == "administrator")
        print("Inspection supervisor")
        supervisor = console.sign_in(root)
        check(access.identity(root, supervisor)[1] == "supervisor")
        key = secrets.token_bytes(32)
        print("Store separately. One-time recovery key:", key.hex())
        check(secrets.compare_digest(_key(), key))
        return backup.create(root, admin, supervisor, path, key)
    finally:
        access.logout(supervisor)
        access.logout(admin)


def _report(result):
    info = result.inventory
    print(
        "Isolated restore passed. Original station not replaced."
        if result.restored
        else "Inspection copy verified. No restore was performed."
    )
    print("Snapshot:", utc(result.created))
    print("Remove the copy no later than:", utc(info.deadline))
    print(f"Runs {info.runs} | Manual cases {info.manual_cases} | Visual cases {info.visual_cases}")
    print(f"Links {info.links} | Crops {info.crops} | Repairs {info.repairs}")
    print(f"Follow-up/cause revisions {info.revisions} | Blind review records {info.blind_records}")
    print(f"Quality rule versions {info.quality_rules} | Quality actions {info.quality_actions}")
    print(f"Account IDs {result.identities} | Source audit events {result.events}")
    print("Keep this SHA-256 separately:", result.fingerprint)
    if result.restored:
        print("Only the original administrator ID has new access. All other IDs are disabled.")
        print("Keep this drill separate. Do not use it as the live station.")


_STATUS = {
    "complete": "Restore confirmed. Data match. Only the administrator is enabled.",
    "interrupted": "Restore interrupted before activation. All accounts are disabled.",
    "unconfirmed": "Activation cannot be confirmed from the retained audit.",
    "access_changed": "Access differs from the initial restore policy. Review accounts.",
    "data_changed": "Destination data differ from the copy. Reconcile later changes.",
}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("create", "verify", "restore", "status"))
    parser.add_argument("--file", required=True, type=Path, help="Absolute private .fvi5 file")
    parser.add_argument(
        "--station", type=Path, help="New directory for restore, existing for status"
    )
    args = parser.parse_args()
    try:
        check(sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty())
        check((args.action in ("restore", "status")) == bool(args.station))
        if args.action == "create":
            result = _create(args.file)
        else:
            print("Use the latest independently held fingerprint. Check custody and deletions.")
            expected = input("Recorded SHA-256: ").strip().lower()
            key = _key()
            if args.action == "verify":
                result = backup.verify(args.file, key, expected)
            elif args.action == "status":
                status = recovery_status.compare(args.station, args.file, key, expected)
                print(_STATUS[status])
                print("Read-only check. Keep the destination isolated. No handover approval.")
                return 0 if status == "complete" else 1
            else:
                print("Restore only in a new private location. Keep both stations stopped.")
                print("Confirm current authorization, retention and no later deletions.")
                check(input("Type RESTORE for this isolated drill: ") == "RESTORE")
                password = console._secret("New administrator password (15-128 characters): ")
                check(password == console._secret("Confirm new password: "))
                result = backup.restore(
                    args.station, args.file, key, expected, password, confirmed=True
                )
        _report(result)
        return 0
    except (backup.Unavailable, access.Denied, OSError, EOFError, KeyboardInterrupt, ValueError):
        print(
            "Inspection backup operation did not complete. Check authorization, custody, "
            "deadlines and isolated paths. Keep any incomplete destination offline.",
            file=sys.stderr,
        )
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
