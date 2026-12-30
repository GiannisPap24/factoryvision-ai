"""Offline two-station rehearsal with one generated, reviewed inspection."""

import hashlib
import io
import re
import secrets
import sys
from contextlib import nullcontext
from dataclasses import astuple, dataclass, replace
from importlib.metadata import version
from pathlib import Path
from uuid import uuid4

from PIL import Image

from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import inspection_snapshot as snapshot
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import traceability as trace
from factoryvision.inference.inspection_vault import check
from factoryvision.inference.probe_accounts import valid_password
from factoryvision.inference.probe_journal import checked_local_path
from factoryvision.inference.visual_store import PHOTO

_ADMIN, _READER = "drill-admin", "drill-reader"
_OPERATOR, _SUPERVISOR = "drill-operator", "drill-supervisor"
_ROLES = {
    _ADMIN: "administrator",
    _READER: "reader",
    _OPERATOR: "operator",
    _SUPERVISOR: "supervisor",
}
_ITEM = trace.Trace("FV-DEMO", "TRAINING", "PART-01", "L1", "AM", "SOURCE", "FRONT")
_OBSERVATION = manual.Observation("Dent", "Major")
_BOX = (25, 25, 75, 75)
_MAX_DRILL = 1024 * 1024


@dataclass(frozen=True)
class Receipt:
    build: str
    fingerprint: str
    transfer: str
    deadline: int
    source_events: int
    destination: str = ""
    handover: str = ""


def _digest(*parts):
    return hashlib.sha256(backup._line(list(parts))).hexdigest()


def build_id():
    """Compare installed code, resources and direct runtime versions across machines."""
    root = Path(__file__).resolve().parents[1]
    files = []
    for path in sorted(root.rglob("*")):
        if path.suffix not in {
            ".py",
            ".json",
            ".toml",
            ".css",
            ".mjs",
            ".js",
            ".md",
            ".ttf",
            ".txt",
            ".webp",
        }:
            continue
        checked_local_path(path)
        with path.open("rb") as file:
            files.append(
                [path.relative_to(root).as_posix(), hashlib.file_digest(file, "sha256").hexdigest()]
            )
    packages = ("torch", "torchvision", "numpy", "pillow", "scikit-learn", "streamlit", "pandas")
    return _digest(
        "factoryvision-station-v1", sys.version_info[:3], [version(p) for p in packages], files
    )


def _frame():
    frame = Image.new("RGB", (192, 128), (44, 75, 88))
    frame.paste((225, 175, 71), (78, 40, 100, 84))
    return frame


def _seed(root):
    """Only called on an exclusively created directory. Never open an operator workspace."""
    passwords = {alias: secrets.token_urlsafe(32) for alias in _ROLES}
    access.initialize(root, _ADMIN, passwords[_ADMIN])
    admin = access.login(root, _ADMIN, passwords[_ADMIN])
    supervisor = operator = None
    try:
        for alias, role in _ROLES.items():
            if alias != _ADMIN:
                access.provision(root, admin, alias, role, passwords[alias])
        operator = access.login(root, _OPERATOR, passwords[_OPERATOR])
        supervisor = access.login(root, _SUPERVISOR, passwords[_SUPERVISOR])
        image = io.BytesIO()
        _frame().save(image, format="PNG")
        with access.bind(root, operator):
            identity = manual.create(
                root,
                key=uuid4().hex,
                payload=image.getvalue(),
                permitted=True,
                confirmed=True,
                source="Upload",
                product="General",
                box=_BOX,
                observation=_OBSERVATION,
                request_review=True,
                production=_ITEM,
            )
        with access.bind(root, supervisor):
            (case,) = manual.cases(root)
            manual.second_review(root, identity, case.version, _OBSERVATION, confirmed=True)
        with vault.open_station(root) as (_, state):
            backup._authorize(root, state, admin, supervisor)
            access._event(state, _ADMIN, "migration.prepare", "ok", access._target(identity))
        return admin, supervisor
    except BaseException:
        access.logout(admin)
        access.logout(supervisor)
        raise
    finally:
        access.logout(operator)


def _receipt(build, summary):
    return Receipt(
        build,
        summary.fingerprint,
        _digest("synthetic-v1", build, summary.fingerprint),
        summary.inventory.deadline,
        summary.events,
    )


def prepare(station, path, key, *, confirmed=False):
    """Generate an independent rehearsal source and an ordinary encrypted 5G.12 copy."""
    with backup._guard():
        check(confirmed is True and type(key) is bytes and len(key) == 32)
        root, path = backup._new_station(station, path)
        check(not vault._present(path))
        build = build_id()
        root.mkdir(mode=0o700, exist_ok=False)
        admin, supervisor = _seed(root)
        try:
            copy = backup.create(root, admin, supervisor, path, key)
            return _receipt(build, copy)
        finally:
            access.logout(admin)
            access.logout(supervisor)


def _check_fixture(records, image):
    """Reject general backups. Match even the generated crop before creating a station."""
    meta, history, cases, count, row, links, link, blob, visual, end = records
    check(meta == image.meta and end == ["end", image.digest])
    check(history == ["history", 0] and visual == ["visual", 0])
    check(cases == ["manual", 11] and count == ["manual_cases", 1] and links == ["fv_trace", 1])
    identity, _, saved = row[:3]
    check(
        row[3:17]
        == [_OPERATOR, "Upload", "General", 192, 128, *_BOX, 96, 64, *astuple(_OBSERVATION), 1]
    )
    check(row[18:21] == [_SUPERVISOR, *astuple(_OBSERVATION)])
    check(link == [identity, trace.SINGLE, *astuple(_ITEM), _OPERATOR])
    check(
        blob
        == [vault.ManualRegions._PREFIX + row[-1].hex(), manual.region(_frame(), _BOX).tobytes()]
    )
    check(
        image.summary.inventory
        == snapshot.Inventory(saved + PHOTO, manual_cases=1, links=1, crops=1)
    )
    check(dict(meta[3]) == _ROLES and meta[2] == _SUPERVISOR)
    target = access._target(identity)
    expected = [
        (_ADMIN, "initialize", ""),
        (_ADMIN, "login", ""),
        (_ADMIN, "add.reader", _READER),
        (_ADMIN, "add.operator", _OPERATOR),
        (_ADMIN, "add.supervisor", _SUPERVISOR),
        (_OPERATOR, "login", ""),
        (_SUPERVISOR, "login", ""),
        (_OPERATOR, "manual.record", target),
        (_SUPERVISOR, "manual.view", ""),
        (_SUPERVISOR, "manual.second_review", target),
        (_ADMIN, "migration.prepare", target),
    ]
    check([event[1:] for event in meta[4]] == [[a, b, "ok", t] for a, b, t in expected])


def _inspect(path, key, transfer):
    check(type(transfer) is str and re.fullmatch("[0-9a-f]{64}", transfer))
    check(vault._regular(path, _MAX_DRILL) > 0)
    build = build_id()
    with path.open("rb") as file:
        expected = hashlib.file_digest(file, "sha256").hexdigest()
    check(secrets.compare_digest(transfer, _digest("synthetic-v1", build, expected)))
    image = backup._load(path, key, expected)
    with path.open("rb") as file:
        _check_fixture(backup._read(file, key, expected), image)
    return image, _receipt(build, image.summary)


def _destination(state, receipt):
    return _digest("destination-v1", receipt.transfer, state["station"])[:32]


def _verify_station(db, state, image, receipt):
    """Repeat the durable checks on restart and at each transition under the vault lock."""
    check(state["recovery"] == backup._origin(image))
    check(hashlib.sha256(bytes.fromhex(state["station"])).hexdigest() != image.meta[1])
    check(receipt.destination == _destination(state, receipt))
    migration = state["migration"]
    check(migration["transfer"] == receipt.transfer)
    phase = migration["phase"]
    check(phase in ("locked", "complete"))
    users = state["accounts"]
    check({a: r["role"] for a, r in users.items()} == _ROLES)
    active = {a for a, r in users.items() if r["enabled"]}
    check(active == (set() if phase == "locked" else {_ADMIN, _READER}))
    if phase == "locked":
        pending = migration["pending"]
        check(
            {a: r["role"] for a, r in pending.items()}
            == {_ADMIN: "administrator", _READER: "reader"}
        )
    else:
        check("pending" not in migration)
    events = state["events"]
    check(events[: receipt.source_events] == image.meta[4])
    tail = events[receipt.source_events :]
    check(tail[0][1:] == [_ADMIN, "migration.receive", "ok", receipt.destination[:16]])
    milestone = [event[2] for event in tail if event[2].startswith("migration.")]
    expected = ["migration.receive"]
    if phase == "complete":
        expected.append("migration.handover")
    check(milestone == expected)
    check(
        all(image.summary.created // 1_000_000 <= e[0] <= backup._now() // 1_000_000 for e in tail)
    )
    check(backup._readback_digest(image.meta, snapshot.capture(db, state)) == image.digest)
    backup._fresh(image.summary)
    return migration


def receive(station, path, key, transfer, administrator, reader, *, confirmed=False):
    """Stage two fresh verifiers outside the disabled roster until both are confirmed."""
    with backup._guard():
        check(confirmed is True and administrator != reader)
        dest, path = backup._new_station(station, path)
        image, receipt = _inspect(path, key, transfer)
        pending = {
            _ADMIN: access._account(_ADMIN, "administrator", administrator),
            _READER: access._account(_READER, "reader", reader),
        }
        with backup._stage(dest, path, key, image) as state:
            receipt = replace(receipt, destination=_destination(state, receipt))
            state["migration"] = {"phase": "locked", "transfer": transfer, "pending": pending}
            access._event(state, _ADMIN, "migration.receive", "ok", receipt.destination[:16])
        with vault.open_station(dest, readonly=True) as (db, state):
            check(_verify_station(db, state, image, receipt)["phase"] == "locked")
        return receipt


def _exercise(root, admin, reader):
    check(access.identity(root, admin) == (_ADMIN, "administrator"))
    with access.bind(root, admin):
        check(not access.can("view"))
        try:
            manual.cases(root)
        except access.Denied:
            pass
        else:
            raise access.Denied()
    with access.bind(root, reader) as identity:
        check(identity == (_READER, "reader"))
        check(
            access.can("view")
            and not any(access.can(a) for a in ("record", "delete", "export", "run", "accounts"))
        )
        (case,) = manual.cases(root)
        check(case.production == trace.Link(_ITEM, _OPERATOR))
        check(case.first == case.second == _OBSERVATION and case.reviewer == _SUPERVISOR)
        check(manual.load_crop(root, case.key, case.version) == manual.region(_frame(), _BOX))
        try:
            access.require(root, "export")
        except access.Denied:
            pass
        else:
            raise access.Denied()


def _finish(root, image, receipt, admin, reader):
    with vault.open_station(root) as (db, state):
        migration = _verify_station(db, state, image, receipt)
        for session, alias in ((admin, _ADMIN), (reader, _READER)):
            grant = access._grant(root, state, session)
            check(grant.alias == alias and not grant.blind)
        if migration["phase"] == "locked":
            state["accounts"].update(migration.pop("pending"))
            access._event(state, _ADMIN, "migration.handover", "ok", receipt.destination[:16])
            migration["phase"] = "complete"
        # A rolling audit at capacity must never evict source evidence on activation.
        check(_verify_station(db, state, image, receipt)["phase"] == "complete")
    with vault.open_station(root, readonly=True) as (db, state):
        check(_verify_station(db, state, image, receipt)["phase"] == "complete")
        event = next(e for e in state["events"] if e[2] == "migration.handover")
        check(event[1:] == [_ADMIN, "migration.handover", "ok", receipt.destination[:16]])
        return replace(
            receipt, handover=_digest("checked-v1", receipt.transfer, receipt.destination, event)
        )


def handover(station, path, key, transfer, destination, administrator, reader, *, confirmed=False):
    """Authenticate again after restart and report only a committed synthetic handover."""
    with backup._guard():
        check(confirmed is True and isinstance(station, Path) and station.is_absolute())
        check(
            ".." not in station.parts and valid_password(administrator) and valid_password(reader)
        )
        check(type(destination) is str and re.fullmatch("[0-9a-f]{32}", destination))
        root = checked_local_path(station).resolve(strict=True)
        path = backup._file(path)
        backup._separate(root, path.parent)
        image, receipt = _inspect(path, key, transfer)
        receipt = replace(receipt, destination=destination)
        with vault.open_station(root, readonly=True) as (db, state):
            migration = _verify_station(db, state, image, receipt)
            # Two logins, four checks, and one handover entry. Recheck under
            # the final write lock as another attempt can consume the margin.
            check(len(state["events"]) + 7 <= access.MAX_EVENTS)
            scope = (
                access._trial_credentials(transfer, state["station"])
                if migration["phase"] == "locked"
                else nullcontext()
            )
        with scope:
            admin = viewer = None
            try:
                admin = access.login(root, _ADMIN, administrator)
                viewer = access.login(root, _READER, reader)
                _exercise(root, admin, viewer)
                return _finish(root, image, receipt, admin, viewer)
            finally:
                access.logout(admin)
                access.logout(viewer)
