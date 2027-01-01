"""Read-only evidence for isolated inspection restores. No repair or account activation."""

import re
from dataclasses import dataclass
from pathlib import Path

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference.inspection_vault import check


@dataclass(frozen=True)
class Report:
    """Only summary facts can leave the restricted read transaction."""

    status: str
    activated: int | None = None  # UTC seconds
    data_match: bool | None = None
    access_match: bool | None = None
    counts: tuple[tuple[str, int, int], ...] = ()


def _accounts(state):
    rows = state["accounts"]
    roles = ("administrator", *access.ROLES)
    check(2 <= len(rows) <= access.passwords.MAX_ACCOUNTS)
    counts = {role: [0, 0] for role in roles}
    for alias, row in rows.items():
        check(access.passwords.valid_alias(alias) and type(row["enabled"]) is bool)
        counts[row["role"]][int(not row["enabled"])] += 1
    check(sum(counts["administrator"]) == 1)
    return tuple((role, on, off) for role, (on, off) in counts.items())


def _activation(state, deadline):
    source, created, approver, fingerprint = state["recovery"]
    check(all(re.fullmatch("[0-9a-f]{64}", s) for s in (source, fingerprint)))
    check(access.passwords.valid_alias(approver))
    check(type(created) is int and type(deadline) is int)
    check(0 < created < deadline <= created + backup.PHOTO)
    event = next((e for e in reversed(state["events"]) if e[2] == "backup.restore"), None)
    if event is None:
        return None
    stamp, actor, action, result, target = event
    check(type(stamp) is int and created // 1_000_000 <= stamp <= backup._now() // 1_000_000)
    check(stamp * 1_000_000 < deadline and result == "ok" and target == fingerprint[:16])
    check(state["accounts"][actor]["role"] == "administrator")
    return event


def _result(event, data, policy, counts):
    if not data:
        status = "data_changed"
    elif not policy:
        status = "access_changed"
    else:
        status = "complete"
    return Report(status, event[0], data, policy, counts)


def _receipt_matches(state, deadline, event):
    receipt = state["restore_receipt"]
    current = backup._receipt(state, deadline, event)
    check(receipt.keys() == current.keys())
    for field in ("version", "activated", "deadline", "activation"):
        check(type(receipt[field]) is type(current[field]) and receipt[field] == current[field])
    for field in ("data", "access"):
        check(re.fullmatch("[0-9a-f]{64}", receipt[field]))
    return receipt["data"] == current["data"], receipt["access"] == current["access"]


def _local(db, state):
    if "migration" in state:
        return Report("migration")
    if "recovery" not in state:
        check("restore_receipt" not in state)
        check(not any(e[2] == "backup.restore" for e in state["events"]))
        return Report("not_restored")
    if "restore_receipt" not in state:
        return Report("unconfirmed")
    counts = _accounts(state)
    deadline = state["restore_receipt"]["deadline"]
    event = _activation(state, deadline)
    if event is None:
        return Report("unconfirmed")
    data, policy = _receipt_matches(state, deadline, event)
    if backup._now() >= deadline:
        return Report("expired")
    # Exhaust the iterator even if a header differs. It authenticates every part
    # and region and checks the outer store index after the final record.
    for _ in backup.snapshot.capture(db, state):
        pass
    if backup._now() >= deadline:
        return Report("expired")
    return _result(event, data, policy, counts)


def inspect(root):
    """Live administrator authorization on both sides of the same read-only scan."""
    current = access._CURRENT.get()
    check(current and current[0] == root and current[2] == "administrator")
    with backup._guard(), vault.open_station(root, readonly=True) as (db, state):
        grant = access._regular_grant(root, state, current[1])
        check(grant.role == "administrator" and not grant.blind)
        result = _local(db, state)
        check(grant == access._regular_grant(root, state, current[1]))
        return result


def _after_copy(events, original):
    # Source events may themselves contain older restores. Only accept an
    # activation *after* the retained source suffix in this destination.
    if len(events) < access.MAX_EVENTS:
        check(events[: len(original)] == original)
        return events[len(original) :]
    check(len(events) == access.MAX_EVENTS)
    for retained in range(len(original), 0, -1):
        if events[:retained] == original[-retained:]:
            return events[retained:]
    return None


def compare(station, path, key, expected):
    """Offline custodian check, including a locked or pre-receipt destination.

    The caller holds the separate archive, key and fingerprint. Return a fixed
    outcome only, never the roster or a way to resume the interrupted operation.
    """
    with backup._guard():
        check(isinstance(station, Path) and station.is_absolute() and ".." not in station.parts)
        dest = backup.checked_local_path(station).resolve(strict=True)
        path = backup._file(path)
        backup._separate(dest, path.parent)
        image = backup._load(path, key, expected)
        check(not any(e[2] == "migration.prepare" for e in image.meta[4]))
        with vault.open_station(dest, readonly=True) as (db, state):
            check("migration" not in state and state.get("recovery") == backup._origin(image))
            _accounts(state)
            roster = sorted([a, r["role"]] for a, r in state["accounts"].items())
            enabled = [a for a, r in state["accounts"].items() if r["enabled"]]
            admin = next(a for a, role in image.meta[3] if role == "administrator")
            after = _after_copy(state["events"], image.meta[4])
            backup._fresh(image.summary)
            digest = backup._readback_digest(image.meta, backup.snapshot.capture(db, state))
            backup._fresh(image.summary)
            if digest != image.digest:
                return "data_changed"
            if after is None:
                return "unconfirmed"
            if not enabled and "restore_receipt" not in state:
                check(roster == image.meta[3])
                check(all(e[1:] == ["-", "login", "denied", ""] for e in after))
                return "interrupted"
            event = _activation(state, image.summary.inventory.deadline)
            if not event or not after or event != after[0]:
                return "unconfirmed"
            if "restore_receipt" in state:
                data, policy = _receipt_matches(state, image.summary.inventory.deadline, event)
                if not data:
                    return "data_changed"
                if not policy:
                    return "access_changed"
            if enabled != [admin] or roster != image.meta[3]:
                return "access_changed"
            return "complete"
