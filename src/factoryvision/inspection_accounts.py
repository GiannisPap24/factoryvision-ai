"""Set up local access to protected inspection workspaces from the trusted workstation console."""

import argparse
import getpass
import sys
import warnings
from pathlib import Path

from factoryvision.inference import inspection_access as accounts
from factoryvision.inference.probe_accounts import valid_alias


def _secret(prompt):
    if not sys.stdin.isatty():
        raise accounts.Denied()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except (getpass.GetPassWarning, EOFError, OSError):
            raise accounts.Denied() from None


def sign_in(root, *, backup=None):
    if not sys.stdin.isatty():
        raise accounts.Denied()
    try:
        print("Inspection account ID: ", end="", file=sys.stderr, flush=True)
        alias = input()
    except (EOFError, OSError):
        raise accounts.Denied() from None
    return accounts.login(root, alias, _secret("Inspection password: "), backup=backup)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "password", "verify-backup"))
    args = parser.parse_args()
    session = None
    try:
        root = Path.cwd()
        if args.action == "verify-backup":
            if not sys.stdin.isatty():
                raise accounts.Denied()
            directory = input("Private cold copy directory containing .factoryvision: ")
            if not directory or not Path(directory).is_absolute():
                raise accounts.Denied()
            session = sign_in(root, backup=Path(directory))
            print("Inspection backup matched the pre-login files. Restore remains untested.")
            return 0
        if args.action == "init":
            if not sys.stdin.isatty():
                raise accounts.Denied()
            alias = input("New administrator ID (3-32, start with a-z, use a-z, 0-9 or hyphens): ")
            if not valid_alias(alias):
                raise accounts.Denied()
        else:
            session = sign_in(root)
        password = _secret("New inspection password (15-128 characters): ")
        if password != _secret("Confirm password: "):
            raise accounts.Denied()
        if session is None:
            accounts.initialize(root, alias, password)
        else:
            accounts.change_password(root, session, password)
        print("Inspection access updated. Sign in again in FactoryVision.")
        return 0
    except (accounts.Denied, OSError, EOFError, KeyboardInterrupt):
        if args.action == "verify-backup":
            print(
                "Backup check failed. Verify the administrator, local files and snapshot.",
                file=sys.stderr,
            )
            return 2
        print(
            "Access update failed. Check the original workspace and account details.",
            file=sys.stderr,
        )
        return 2
    finally:
        accounts.logout(session)


if __name__ == "__main__":
    raise SystemExit(main())
