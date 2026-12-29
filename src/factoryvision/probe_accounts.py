"""Set up local access to synthetic diagnostics from the trusted workstation console."""

import argparse
import getpass
import sys
import warnings
from pathlib import Path

from factoryvision.inference import probe_accounts as accounts


def _secret(prompt):
    if not sys.stdin.isatty():
        raise accounts.Denied()
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        try:
            return getpass.getpass(prompt)
        except (getpass.GetPassWarning, EOFError, OSError):
            raise accounts.Denied() from None


def sign_in(root):
    if not sys.stdin.isatty():
        raise accounts.Denied()
    try:
        print("Diagnostics account ID: ", end="", file=sys.stderr, flush=True)
        alias = input()
    except (EOFError, OSError):
        raise accounts.Denied() from None
    return accounts.login(root, alias, _secret("Diagnostics password: "))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("init", "password"))
    args = parser.parse_args()
    session = None
    try:
        root = Path.cwd()
        if args.action == "init":
            if not sys.stdin.isatty():
                raise accounts.Denied()
            alias = input("New administrator ID (3-32, start with a-z, use a-z, 0-9 or hyphens): ")
            if not accounts.valid_alias(alias):
                raise accounts.Denied()
        else:
            session = sign_in(root)
        password = _secret("New diagnostics password (15-128 characters): ")
        if password != _secret("Confirm password: "):
            raise accounts.Denied()
        if session is None:
            accounts.initialize(root, alias, password)
        else:
            accounts.change_password(root, session, password)
        print("Diagnostics access updated. Sign in again in Demo.")
        return 0
    except (accounts.Denied, OSError, EOFError, KeyboardInterrupt):
        print(
            "Access update failed. Check the original workspace and account details.",
            file=sys.stderr,
        )
        return 2
    finally:
        accounts.logout(session)


if __name__ == "__main__":
    raise SystemExit(main())
