"""Inspection-only identities, role checks and per-station action attribution."""

import hashlib
import secrets
import time
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from threading import Lock
from weakref import WeakKeyDictionary

from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import probe_accounts as passwords
from factoryvision.inference.inspection_vault import Denied, check, protected
from factoryvision.inference.probe_journal import checked_local_path

LIFETIME = 15 * 60
MAX_EVENTS = 1024
ROLES = ("reader", "operator", "supervisor", "researcher")
_PERMISSIONS = {
    "researcher": {"evidence"},
    "reader": {"view"},
    "operator": {"view", "run", "record", "review", "reinspect", "investigate"},
    "supervisor": {
        "view",
        "run",
        "record",
        "review",
        "operations",
        "reinspect",
        "investigate",
        "confirm_cause",
        "quality_rules",
        "quality_decision",
        "assign",
        "retain",
        "export",
        "delete",
        "second_review",
        "blind_request",
        "blind_results",
    },
    "administrator": {"accounts", "audit"},
}
_CURRENT = ContextVar("inspection_identity", default=None)
_VALIDATING_SEALED = ContextVar("inspection_sealed_format", default=False)
_TRIAL = ContextVar("inspection_trial", default=None)
_SESSIONS = WeakKeyDictionary()
_LOCK = Lock()


class Session:
    """An opaque, non-transferable handle held by one Streamlit session."""


@dataclass(frozen=True, repr=False)
class _Grant:
    root: Path
    station: str
    alias: str
    role: str
    salt: str
    deadline: float
    blind: bool = False
    trial: tuple[str, str] | None = None


def _event(state, actor, action, result, target=""):
    if "backup_matched" in state and (
        action.startswith(("add.", "replace.")) or action in ("disable", "password")
    ):
        state["backup_changed"] = True
    events = state["events"]
    events.append([int(time.time()), actor, action, result, target])
    del events[:-MAX_EVENTS]


def _account(alias, role, password):
    try:
        salt, verifier = passwords._credentials(alias, password)
    except (ValueError, OSError, MemoryError, passwords.Denied):
        raise Denied() from None
    return dict(
        role=role, salt=salt.hex(), verifier=verifier.hex(), enabled=True, failures=0, retry=0
    )


def initialize(root, alias, password):
    """Exclusive bootstrap from a private local console. Never adopt owner data."""
    admin = _account(alias, "administrator", password)
    with vault.open_station(root, create=True) as (_, state):
        state["accounts"][alias] = admin
        _event(state, alias, "initialize", "ok")


@contextmanager
def _trial_credentials(transfer, station):
    """Exercise staged passwords only inside a single verified rehearsal."""
    token = _TRIAL.set((transfer, station))
    try:
        yield
    finally:
        _TRIAL.reset(token)


def _session_accounts(state):
    trial = _TRIAL.get()
    if trial is None:
        # Even a partially activated roster must stay unusable during a drill.
        if "migration" in state:
            check(state["migration"].get("phase") == "complete")
        return state["accounts"]
    migration = state.get("migration")
    check(migration and migration["phase"] == "locked")
    check(trial == (migration["transfer"], state["station"]))
    check(not any(row["enabled"] for row in state["accounts"].values()))
    return migration["pending"]


def login(root, alias, password, *, backup=None, blind=False):
    check(type(blind) is bool and not (backup is not None and blind))
    check(_TRIAL.get() is None or (not blind and backup is None))
    check(passwords.valid_alias(alias) and type(password) is str and 0 < len(password) <= 128)
    with vault.open_station(root) as (_, state):
        account = _session_accounts(state).get(alias)
        now = int(time.time())
        if account:
            check(account["retry"] <= now)
            salt = bytes.fromhex(account["salt"])
            verifier = bytes.fromhex(account["verifier"])
        else:
            salt, verifier = secrets.token_bytes(16), secrets.token_bytes(32)
        match = secrets.compare_digest(passwords._derive(password, salt), verifier)
        accepted = bool(
            account and match and account["enabled"] and account["role"] in _PERMISSIONS
        )
        if account:
            attempts = 0 if accepted else account["failures"] + 1
            account.update(failures=attempts % 5, retry=now + 60 if attempts == 5 else 0)
        if accepted:
            check(not blind or account["role"] in ("operator", "supervisor"))
            grant = _Grant(
                checked_local_path(root),
                state["station"],
                alias,
                account["role"],
                account["salt"],
                time.monotonic() + LIFETIME,
                blind,
                _TRIAL.get(),
            )
            if backup is not None:
                # The login event itself changes the file. Compare the cold pair under
                # the station lock after authentication, before any database write.
                check(grant.role == "administrator")
                vault.compare_copy(root, backup)
                state["backup_matched"] = int(time.time())
                state["backup_changed"] = False
                _event(state, alias, "backup.compare", "ok")
            _event(state, alias, "blind_login" if blind else "login", "ok")
        else:
            # Failed attempts are not proof that the supplied identity was present.
            _event(state, "-", "login", "denied")
    check(accepted)
    session = Session()
    with _LOCK:
        _SESSIONS[session] = grant
    return session


def logout(session):
    if type(session) is Session:
        with _LOCK:
            _SESSIONS.pop(session, None)


def _grant(root, state, session):
    check(type(session) is Session)
    with _LOCK:
        grant = _SESSIONS.get(session)
    check(
        grant
        and grant.trial is _TRIAL.get()
        and grant.root == checked_local_path(root)
        and grant.station == state["station"]
        and time.monotonic() < grant.deadline
    )
    account = _session_accounts(state)[grant.alias]
    check(account["enabled"] and grant.salt == account["salt"] and grant.role == account["role"])
    return grant


def identity(root, session):
    with vault.open_station(root) as (_, state):
        grant = _grant(root, state, session)
        return grant.alias, "blind" if grant.blind else grant.role


@contextmanager
def bind(root, session):
    """Scope UI hints to this rerun. Authorization always re-reads the live account."""
    alias, role = identity(root, session)
    token = _CURRENT.set((root, session, role, alias))
    try:
        yield alias, role
    finally:
        _CURRENT.reset(token)


def dashboard_role(root):
    """Derive the route on the server. Re-read the live grant on every jump."""
    current = _CURRENT.get()
    if current is None:
        check(not protected(root))
        return "owner"
    return identity(root, current[1])[1]


def backup_status(root):
    """Only the last check time and a subsequent change indicator leave the vault."""
    current = _CURRENT.get()
    check(current)
    with vault.open_station(root) as (_, state):
        grant = _grant(root, state, current[1])
        check(
            not grant.blind and grant.role in ("reader", "operator", "supervisor", "administrator")
        )
        stamp = state.get("backup_matched")
        if type(stamp) is not int or not 0 < stamp <= time.time():
            return None
        return stamp, state.get("backup_changed", True)


def actor():
    """The bound account ID, or None in an owner workspace. Never take it from a form."""
    current = _CURRENT.get()
    return current[3] if current else None


@contextmanager
def _sealed_format():
    """Validate detached records as enrolled data without creating an identity or grant."""
    token = _VALIDATING_SEALED.set(True)
    try:
        yield
    finally:
        _VALIDATING_SEALED.reset(token)


def attributed_rows():
    """Format selection for decoders only. Never use as authorization."""
    return _VALIDATING_SEALED.get() or actor() is not None


def blind_session():
    current = _CURRENT.get()
    return current is not None and current[2] == "blind"


_BLIND = frozenset({"blind_next", "blind_commit", "blind_reveal"})


def can(action):
    current = _CURRENT.get()
    if blind_session():
        return action in _BLIND
    return current is None or action in _PERMISSIONS[current[2]]


def _permitted(state, grant, action, label):
    if grant.trial is not None:
        if grant.role == "reader" and label == "manual.view" and action == "view":
            return True
        _event(state, grant.alias, label, "denied")
        return False
    permissions = _PERMISSIONS[grant.role]
    if grant.blind:
        if action in _BLIND and label == "visual." + action:
            return True
    elif (action == "expire" and "view" in permissions) or action in permissions:
        return True
    _event(state, grant.alias, label, "denied")
    return False


def _target(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:16] if value else ""


@contextmanager
def storage(root, kind, action, target, create, local):
    """Roles and writes share one transaction. Refuse missing and foreign sessions."""
    current = _CURRENT.get()
    if current is None and not protected(root):
        with local() as pair:
            yield pair[0], pair[1], None
        return
    check(current)
    label = kind + "." + action
    failure = None
    with vault.open_station(root) as (db, state):
        grant = _grant(root, state, current[1])
        allowed = _permitted(state, grant, action, label)
        if allowed and "view" not in _PERMISSIONS[grant.role]:
            _event(state, grant.alias, label, "denied")
            allowed = False
        if allowed:
            original = state["stores"].get(kind)
            try:
                with vault.payload(db, state, kind, create) as pair:
                    regions = None
                    if kind == "manual":
                        regions = vault.ManualRegions(db, state)
                    elif (
                        kind == "visual"
                        and grant.blind
                        and action in ("blind_next", "blind_commit")
                    ):
                        from factoryvision.inference.blind_eligibility import BlindRegions

                        regions = BlindRegions(db, state)
                    elif kind == "visual":
                        regions = vault.VisualRepairRegions(db, state)
                    yield pair[0], pair[1], regions
            except ValueError as exc:
                # A stale selection may already have committed retention housekeeping.
                failure = exc
            _grant(root, state, current[1])
            changed = original != state["stores"].get(kind)
            if changed and "backup_matched" in state:
                state["backup_changed"] = True
            if action != "expire" or failure or changed:
                _event(state, grant.alias, label, "failed" if failure else "ok", _target(target))
    check(allowed)
    if failure:
        raise failure


def _authorize(root, session, action, label, target):
    with vault.open_station(root) as (_, state):
        grant = _grant(root, state, session)
        allowed = _permitted(state, grant, action, label)
        if allowed:
            _event(state, grant.alias, label, "authorized", _target(target))
    check(allowed)


def require(root, action, target=""):
    """Guard attempts before model dispatch or session-only review."""
    current = _CURRENT.get()
    if current is not None:
        _authorize(root, current[1], action, action, target)
    else:
        check(not protected(root))


def recheck(root):
    """Discard a late result if access changed while the worker was busy."""
    current = _CURRENT.get()
    if current is None:
        check(not protected(root))
    else:
        check(identity(root, current[1])[1] in ROLES and can("run"))


def session_action(action, target):
    """Check actions on in-memory research results even without a persistent store."""
    current = _CURRENT.get()
    require(current[0] if current else Path.cwd(), action, target)


def download(data):
    """Revalidate the captured server handle in Streamlit's deferred download thread."""
    current = _CURRENT.get()
    if current is None:
        return data
    root, session, _, _ = current

    def deliver():
        try:
            _authorize(root, session, "export", "download", "")
        except Denied:
            return b""
        return data

    return deliver


def deferred_export(root, target, build):
    """Rebind only the initiating identity when Streamlit requests a fresh report."""
    require(root, "export", target)
    current = _CURRENT.get()
    session = current[1] if current else None

    def deliver():
        try:
            if session is None:
                check(_CURRENT.get() is None and not protected(root))
                return build()
            with bind(root, session):
                check(can("export"))
                return build()
        except (Denied, ValueError, OSError):
            # Never serve stale bytes or expose storage diagnostics to a download.
            return b""

    return deliver


def _regular_grant(root, state, session):
    grant = _grant(root, state, session)
    check(grant.trial is None)
    return grant


def roster(root, session):
    with vault.open_station(root) as (_, state):
        check(_regular_grant(root, state, session).role == "administrator")
        return [(a, v["role"], v["enabled"]) for a, v in sorted(state["accounts"].items())]


def activity(root, session):
    with vault.open_station(root) as (_, state):
        check(_regular_grant(root, state, session).role == "administrator")
        return tuple(tuple(row) for row in reversed(state["events"]))


def provision(root, session, alias, role, password, *, replace=False):
    check(role in ROLES and type(replace) is bool)
    with vault.open_station(root) as (_, state):
        grant = _regular_grant(root, state, session)
        check(grant.role == "administrator" and passwords.valid_alias(alias))
        accounts = state["accounts"]
        if replace:
            check(alias in accounts and accounts[alias]["role"] != "administrator")
        else:
            check(alias not in accounts and len(accounts) < passwords.MAX_ACCOUNTS)
        accounts[alias] = _account(alias, role, password)
        _event(state, grant.alias, ("replace." if replace else "add.") + role, "ok", alias)


def disable(root, session, alias):
    with vault.open_station(root) as (_, state):
        grant = _regular_grant(root, state, session)
        check(grant.role == "administrator" and passwords.valid_alias(alias))
        account = state["accounts"][alias]
        check(account["role"] != "administrator" and account["enabled"])
        account["enabled"] = False
        _event(state, grant.alias, "disable", "ok", alias)


def change_password(root, session, password):
    with vault.open_station(root) as (_, state):
        grant = _regular_grant(root, state, session)
        check(not grant.blind)
        state["accounts"][grant.alias] = _account(grant.alias, grant.role, password)
        _event(state, grant.alias, "password", "ok")
