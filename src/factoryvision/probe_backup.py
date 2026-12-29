"""Offline maintenance of Windows synthetic diagnostics. Stop the app first."""

import argparse
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

from factoryvision import probe_accounts as console
from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_backup as backup
from factoryvision.inference import probe_readiness
from factoryvision.inference.probe_backup_cipher import require


def _describe(result):
    stamp = datetime.fromtimestamp(result.created, UTC).strftime("%Y-%m-%d %H:%M:%S")
    print(f"Verified backup from {stamp} UTC")
    print(
        f"{result.requests} requests, {result.actions} actions, {result.archives} archives, "
        f"{result.accounts} accounts. Independent log: {'yes' if result.audited else 'no'}."
    )
    print(f"Backup SHA-256: {result.fingerprint}")


def _key():
    value = console._secret("Recovery key (64 hex characters): ")
    require(len(value) == 64)
    key = bytes.fromhex(value)
    require(len(key) == 32)
    return key


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("create", "verify", "restore", "readiness"))
    parser.add_argument("--file", type=Path, required=True, help="Absolute private .fvbk path")
    parser.add_argument("--station", type=Path, help="New absolute workspace for restore only")
    parser.add_argument(
        "--reference",
        type=Path,
        help="Optional retained original audit folder for verification and restore",
    )
    parser.add_argument(
        "--scratch", type=Path, help="Private local parent for a readiness drill only"
    )
    args = parser.parse_args()
    session = None
    try:
        require(sys.stdin.isatty() and sys.stdout.isatty() and sys.stderr.isatty())
        require((args.action == "restore") == bool(args.station))
        require(args.scratch is None or args.action == "readiness")
        if args.action == "readiness":
            require(args.reference is not None)
            root = Path.cwd()
            session = console.sign_in(root)
            ac.require(root, session, "administrator")
            prompt = "DRILL" if args.scratch is not None else "CHECK"
            print("Synthetic diagnostics only. Stop the app. Success updates the local record.")
            print(
                "Use the latest independently held fingerprint and the complete retained event log."
            )
            if args.scratch is not None:
                print("Private scratch storage will hold a temporary, inactive station.")
            require(input(f"Confirm these conditions. Type {prompt}: ") == prompt)
            expected = input("Latest SHA-256 from the separate record: ").strip().lower()
            point = probe_readiness.check(
                root,
                session,
                args.file,
                _key(),
                expected,
                reference=args.reference,
                scratch=args.scratch,
            )
            when = datetime.fromtimestamp(point.created, UTC).strftime("%Y-%m-%d %H:%M:%S UTC")
            print(f"Recovery point verified | {when} | {point.events} events | {point.fingerprint}")
            print(
                "Inactive restore drill passed. No station activated."
                if args.scratch
                else "No restore drill performed by this check."
            )
            return 0
        if args.action == "create":
            require(args.reference is None)
            root = Path.cwd()
            session = console.sign_in(root)
            ac.require(root, session, "administrator")
            print(
                "Use a private console with recording off. Keep the key separately from the file."
            )
            require(input("App stopped and key storage ready? Type CREATE: ") == "CREATE")
            key = secrets.token_bytes(32)
            print("Save this one-time display of the recovery key:", key.hex())
            require(secrets.compare_digest(key, _key()))
            result = backup.create(root, session, args.file, key)
            _describe(result)
            print("Retain the latest verified SHA-256 independently. Close this private console.")
            return 0
        expected = input("Latest SHA-256 from the separate record: ").strip().lower()
        key = _key()
        result = backup.verify(args.file, key, expected, reference=args.reference)
        _describe(result)
        if args.action == "restore":
            print(
                "Confirm the old station is retired and no later work is outstanding. "
                "Keep all original evidence. Other accounts will be disabled."
            )
            require(
                input("Type RESTORE and a space followed by the first 12 fingerprint digits: ")
                == "RESTORE " + expected[:12]
            )
            password = console._secret("New administrator password (15-128 characters): ")
            require(password == console._secret("Confirm new password: "))
            restored = backup.restore(
                args.station,
                args.file,
                key,
                expected,
                password,
                retired=True,
                reference=args.reference,
            )
            require(restored == result)
            print(
                "Restored and verified. Sign in with the original administrator ID. "
                "Reauthorize a supervisor first and review history before resuming work."
            )
        return 0
    except (Exception, KeyboardInterrupt):
        print(
            "Operation not confirmed. Use a private interactive Windows console. "
            "Check access, key, receipt and storage. Preserve every file. "
            "Do not launch a partially restored station.",
            file=sys.stderr,
        )
        return 2
    finally:
        ac.logout(session)


if __name__ == "__main__":
    raise SystemExit(main())
