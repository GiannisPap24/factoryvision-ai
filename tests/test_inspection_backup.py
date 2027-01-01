"""Only disposable enrolled Windows stations and synthetic observations."""

import hashlib
import io
import secrets
import sys
from dataclasses import replace
from datetime import timedelta

import pytest
from test_blind_review import assign, participants, save
from test_follow_up import OPEN
from test_inspection_access import station as station
from test_reinspection import DECISION, original, picture
from test_reporting import snapshot
from test_root_cause import SUSPECT
from test_traceability import ITEM

from factoryvision import inspection_backup as cli
from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import inspection_history as history
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import visual_store as visual


@pytest.fixture
def paths(tmp_path_factory):
    path = tmp_path_factory.mktemp("held") / "private.fvi5"
    destination = tmp_path_factory.mktemp("drills") / "new"
    return path, destination, secrets.token_bytes(32)


def create(root, users, path, key):
    return backup.create(root, users["administrator"], users["supervisor"], path, key)


def record(root, users):
    with access.bind(root, users["operator"]):
        run = history.from_batch(snapshot())
        history.append(root, run, production={"Image 001": ITEM})
        return run


def contents(root):
    return [(root / rel).read_bytes() for rel in (vault.FILE, vault.MARKER)]


def test_recover_complete_station(tmp_path, station, paths):
    users, old = station
    path, dest, key = paths
    run = record(tmp_path, users)
    identity = assign(tmp_path, users)
    first, second = participants(tmp_path, station)
    for handle in (first, second):
        with access.bind(tmp_path, handle):
            save(tmp_path, blind.offer(tmp_path))
    with access.bind(tmp_path, users["operator"]):
        case_id = original(tmp_path, requested=True)
        view = visual.inventory(tmp_path)
        visual.investigate(tmp_path, identity, view.token, SUSPECT, acknowledged=True)
        visual.reinspect(
            tmp_path, identity, visual.inventory(tmp_path).token, picture(False), DECISION
        )
    with access.bind(tmp_path, users["supervisor"]):
        (case,) = manual.cases(tmp_path)
        manual.second_review(tmp_path, case_id, case.version, case.first, confirmed=True)
        (case,) = manual.cases(tmp_path)
        manual.reinspect(tmp_path, case_id, case.version, picture(False), DECISION)
        (case,) = manual.cases(tmp_path)
        plan = replace(OPEN, due=visual.today() + timedelta(days=2))
        visual.follow_up(tmp_path, visual.inventory(tmp_path).token, identity, plan, confirmed=True)
        visual.pin(tmp_path, visual.inventory(tmp_path).token, identity, confirmed=True)
        view = visual.inventory(tmp_path)
        pixels = manual.load_crop(tmp_path, case_id, case.version)
        repaired = manual.load_after(tmp_path, case_id, case.version)
        evidence = visual.load(tmp_path, view.token, identity)
        after = visual.load_after(tmp_path, identity, view.token)
    events = access.activity(tmp_path, users["administrator"])
    before = contents(tmp_path)
    verified = create(tmp_path, users, path, key)
    raw = path.read_bytes()
    assert all(
        value not in raw
        for value in (
            b"LOT-007",
            b"shift-operator",
            old.encode(),
            key,
            b"SQLite format",
            case_id.encode(),
        )
    )
    assert not verified.restored and not dest.exists()
    assert verified.fingerprint == hashlib.sha256(raw).hexdigest()
    assert verified == backup.verify(path, key, verified.fingerprint)
    counts = verified.inventory
    assert (counts.runs, counts.manual_cases, counts.visual_cases, counts.links) == (1, 1, 1, 3)
    assert (counts.repairs, counts.crops, counts.revisions, counts.blind_records) == (2, 4, 2, 3)
    assert counts.deadline == min(case.saved, view.entries[0].saved) + visual.PHOTO
    new = secrets.token_urlsafe(27)
    result = backup.restore(dest, path, key, verified.fingerprint, new, confirmed=True)
    assert result == replace(verified, restored=True)
    assert before == contents(tmp_path) and raw == path.read_bytes()
    assert vault.protected(dest) and contents(dest)[1] != before[1]
    with pytest.raises(access.Denied):
        access.login(dest, "shift-admin", old)
    with pytest.raises(access.Denied):
        access.login(dest, "shift-supervisor", old)
    admin = access.login(dest, "shift-admin", new)
    assert [a for a, _, enabled in access.roster(dest, admin) if enabled] == ["shift-admin"]
    audit = access.activity(dest, admin)
    assert audit[-len(events) :] == events
    assert any(e[2] == "backup.restore" for e in audit)
    with access.bind(dest, admin), pytest.raises(access.Denied):
        manual.cases(dest)
    access.provision(dest, admin, "drill-reader", "reader", new)
    with access.bind(dest, access.login(dest, "drill-reader", new)):
        assert history.browse(dest).runs == (run,)
        link = history.production_links(dest, run)["Image 001"]
        assert link.trace == ITEM and link.operator == "shift-operator"
        assert manual.cases(dest) == (case,)
        assert manual.load_crop(dest, case_id, case.version) == pixels
        assert manual.load_after(dest, case_id, case.version) == repaired
        current = visual.inventory(dest)
        assert current.entries == view.entries
        copy = visual.load(dest, current.token, identity)
        assert (copy.info, copy.grid, copy.crop) == (evidence.info, evidence.grid, evidence.crop)
        assert visual.load_after(dest, identity, current.token) == after
        assert not access.can("export") and not access.can("delete")


def test_dual_control_no_owner_or_revoked_approval(tmp_path, station, paths):
    users, password = station
    path, _, key = paths
    record(tmp_path, users)
    admin = users["administrator"]
    blind_handle = access.login(tmp_path, "shift-supervisor", password, blind=True)
    before = contents(tmp_path)
    for wrong in (
        None,
        admin,
        users["reader"],
        users["operator"],
        users["researcher"],
        blind_handle,
    ):
        with pytest.raises(backup.Unavailable):
            backup.create(tmp_path, admin, wrong, path, key)
    with pytest.raises(backup.Unavailable):
        backup.create(tmp_path, users["supervisor"], users["supervisor"], path, key)
    assert before == contents(tmp_path)
    access.disable(tmp_path, admin, "shift-supervisor")
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    assert not list(path.parent.iterdir())


def test_no_owner_bootstrap_or_empty_backup(tmp_path, paths):
    path, _, key = paths
    with pytest.raises(backup.Unavailable):
        backup.create(tmp_path, None, None, path, key)
    assert not list(tmp_path.iterdir()) and not path.exists()


def test_expired_crop_is_refused_before_any_file(tmp_path, station, paths, monkeypatch):
    users, _ = station
    path, dest, key = paths
    with access.bind(tmp_path, users["operator"]):
        original(tmp_path)
        (case,) = manual.cases(tmp_path)
    before = contents(tmp_path)
    copy = create(tmp_path, users, path, key)
    monkeypatch.setattr(backup, "_now", lambda: case.saved + visual.PHOTO)
    with pytest.raises(backup.Unavailable):
        backup.verify(path, key, copy.fingerprint)
    with pytest.raises(backup.Unavailable):
        backup.restore(dest, path, key, copy.fingerprint, secrets.token_urlsafe(), confirmed=True)
    monkeypatch.setattr(
        backup, "_write", lambda *a: pytest.fail("Expired data reached file writer")
    )
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path.with_name("expired.fvi5"), key)
    assert before == contents(tmp_path) and not dest.exists()
    assert list(path.parent.iterdir()) == [path]


def test_visual_renewal_retains_absolute_deadline_without_crop(
    tmp_path, station, paths, monkeypatch
):
    users, _ = station
    path, dest, key = paths
    from test_reinspection import archive

    instant = [backup._now()]
    start = instant[0]
    monkeypatch.setattr(visual, "_now", lambda: instant[0])
    monkeypatch.setattr(backup, "_now", lambda: instant[0])
    with access.bind(tmp_path, users["supervisor"]):
        identity = archive(tmp_path)
        for day in (10, 120):
            instant[0] = start + day * visual.DAY
            visual.pin(tmp_path, visual.inventory(tmp_path).token, identity, confirmed=True)
        (entry,) = visual.inventory(tmp_path).entries
        assert not entry.has_crop and entry.expires == start + 300 * visual.DAY
    instant[0] = entry.expires - 2 * visual.DAY
    point = create(tmp_path, users, path, key)
    assert point.inventory.deadline == entry.expires and point.inventory.crops == 0
    instant[0] += visual.DAY
    password = secrets.token_urlsafe()
    backup.restore(dest, path, key, point.fingerprint, password, confirmed=True)
    admin = access.login(dest, "shift-admin", password)
    access.provision(dest, admin, "reviewer", "reader", password)
    with access.bind(dest, access.login(dest, "reviewer", password)):
        assert visual.inventory(dest).entries == (entry,)
        instant[0] = entry.expires
        assert not visual.inventory(dest).entries
    with pytest.raises(backup.Unavailable):
        backup.verify(path, key, point.fingerprint)


def test_tampering_wrong_key_independent_receipt_and_distinct_format(
    tmp_path, station, paths, monkeypatch
):
    users, _ = station
    path, dest, key = paths
    record(tmp_path, users)
    monkeypatch.setattr(backup, "_BLOCK", 1024)
    point = create(tmp_path, users, path, key)
    raw = path.read_bytes()
    assert point.inventory.deadline == point.created + visual.PHOTO
    assert point.inventory.runs == 1 and not point.inventory.crops
    for secret, expected in (
        (secrets.token_bytes(32), point.fingerprint),
        (key, "0" * 64),
        (key, ""),
    ):
        with pytest.raises(backup.Unavailable):
            backup.verify(path, secret, expected)
    # Even with a recomputed file digest a broken or missing authenticated block fails.
    damaged = path.with_name("broken.fvi5")
    start = len(backup._MAGIC) + 16
    end = start + 4 + int.from_bytes(raw[start : start + 4])
    for content in (
        b"FVBACK01" + raw[8:],
        raw[:-1],
        raw + b"x",
        raw[:start] + raw[end:],
        raw[:end] + raw[start:],
        raw[:-7] + bytes([raw[-7] ^ 1]) + raw[-6:],
        backup.cipher.seal(key, b"synthetic-only"),
    ):
        damaged.write_bytes(content)
        with pytest.raises(backup.Unavailable):
            backup.restore(
                dest,
                damaged,
                key,
                hashlib.sha256(content).hexdigest(),
                secrets.token_urlsafe(),
                confirmed=True,
            )
        assert not dest.exists()
    assert path.read_bytes() == raw


def test_disjoint_exclusive_paths_and_no_overwrite(tmp_path, station, paths):
    users, _ = station
    path, dest, key = paths
    record(tmp_path, users)
    for bad in (
        tmp_path / "self.fvi5",
        path.with_suffix(".fvbk"),
        path.parent / ".." / "test.fvi5",
        path.with_name("relative.fvi5").relative_to(path.parent),
    ):
        with pytest.raises(backup.Unavailable):
            create(tmp_path, users, bad, key)
    point = create(tmp_path, users, path, key)
    original_bytes = path.read_bytes()
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    assert path.read_bytes() == original_bytes
    hard = path.with_name("alias.fvi5")
    hard.hardlink_to(path)
    with pytest.raises(backup.Unavailable):
        backup.verify(hard, key, point.fingerprint)
    hard.unlink()
    password = secrets.token_urlsafe()
    for folder, confirm in (
        (tmp_path, True),
        (tmp_path / "child", True),
        (path.parent / "new", True),
        (dest.parent, True),
        (dest, False),
        (dest, 1),
    ):
        with pytest.raises(backup.Unavailable):
            backup.restore(folder, path, key, point.fingerprint, password, confirmed=confirm)
    assert not dest.exists()
    with pytest.raises(backup.Unavailable):
        backup.restore(dest, path, key, point.fingerprint, "short", confirmed=True)
    assert not dest.exists()


def test_unknown_missing_or_undeclared_payload_never_publishes(tmp_path, station, paths):
    users, _ = station
    path, _, key = paths
    with access.bind(tmp_path, users["operator"]):
        original(tmp_path)
    before = contents(tmp_path)
    with vault.open_station(tmp_path) as (db, state):
        vault._store(db, state, "unknown", b"unexpected")
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    with vault.open_station(tmp_path) as (db, state):
        db.execute("DELETE FROM sealed WHERE kind='unknown'")
        state["stores"].pop("unknown")
        db.execute("DELETE FROM sealed WHERE kind LIKE 'manual-region-%'")
    damaged = contents(tmp_path)
    assert damaged != before
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    assert not list(path.parent.iterdir()) and contents(tmp_path) == damaged


def test_wrong_product_link_and_unknown_actor_fail_closed(tmp_path, station, paths):
    users, _ = station
    path, _, key = paths
    record(tmp_path, users)
    for column, value in (("operator", "not-enrolled"), ("image", "Image 019")):
        with (
            vault.open_station(tmp_path) as (db, state),
            vault.payload(db, state, "history", False) as (memory, _),
        ):
            memory.execute("UPDATE fv_trace SET operator='shift-operator'")
            memory.execute(f"UPDATE fv_trace SET {column}=?", (value,))
        with pytest.raises(backup.Unavailable):
            create(tmp_path, users, path, key)
    assert not list(path.parent.iterdir())
    assert access.actor() is None and not access.attributed_rows()


def test_readback_failure_leaves_no_enabled_users(tmp_path, station, paths, monkeypatch):
    users, _ = station
    path, dest, key = paths
    record(tmp_path, users)
    before = contents(tmp_path)
    point = create(tmp_path, users, path, key)

    def interrupted(*args):
        raise OSError("private")

    monkeypatch.setattr(backup.snapshot, "capture", interrupted)
    with pytest.raises(backup.Unavailable) as error:
        backup.restore(dest, path, key, point.fingerprint, secrets.token_urlsafe(), confirmed=True)
    assert "private" not in str(error.value)
    assert before == contents(tmp_path) and access.protected(dest)
    with vault.open_station(dest, readonly=True) as (_, state):
        assert state["accounts"] and not any(a["enabled"] for a in state["accounts"].values())
    with pytest.raises(backup.Unavailable):
        backup.restore(dest, path, key, point.fingerprint, secrets.token_urlsafe(), confirmed=True)


def test_approval_expires_during_publication(tmp_path, station, paths, monkeypatch):
    users, _ = station
    path, _, key = paths
    record(tmp_path, users)
    load = backup._load

    def revoked(*args):
        image = load(*args)
        access.logout(users["supervisor"])
        return image

    monkeypatch.setattr(backup, "_load", revoked)
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    assert not list(path.parent.iterdir())


def test_readonly_rejects_sql_and_account_writes(tmp_path, station):
    before = contents(tmp_path)
    with pytest.raises(vault.Denied), vault.open_station(tmp_path, readonly=True) as (db, _):
        db.execute("DELETE FROM sealed")
    with pytest.raises(vault.Denied), vault.open_station(tmp_path, readonly=True) as (_, state):
        state["events"].clear()
    assert contents(tmp_path) == before


def test_console_requires_private_interactive_streams(paths, monkeypatch):
    path, _, _ = paths
    monkeypatch.setattr(sys, "argv", ["backup", "create", "--file", str(path)])
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr("builtins.input", lambda *_: pytest.fail("unexpected interaction"))
    assert cli.main() == 2 and not path.exists()


def test_console_distinguishes_a_copy_from_a_drill(tmp_path, station, paths, monkeypatch):
    users, original_password = station
    path, dest, _ = paths
    record(tmp_path, users)
    monkeypatch.chdir(tmp_path)

    class Terminal(io.StringIO):
        def isatty(self):
            return True

    terminal = Terminal()
    for stream in ("stdin", "stdout", "stderr"):
        monkeypatch.setattr(sys, stream, terminal)

    def invoke(action, replies, *args):
        terminal.seek(0)
        terminal.truncate()
        lines = iter(replies)
        monkeypatch.setattr("builtins.input", lambda *_: next(lines))
        monkeypatch.setattr(sys, "argv", ["backup", action, "--file", str(path), *args])
        return cli.main(), terminal.getvalue()

    def repeat_secret(prompt):
        if prompt.startswith("Inspection password"):
            return original_password
        return terminal.getvalue().split("One-time recovery key: ")[1].splitlines()[0]

    monkeypatch.setattr(cli.console, "_secret", repeat_secret)
    assert invoke("create", ["cancel"])[0] == 2
    assert invoke("verify", [], "--station", str(dest))[0] == 2
    assert not path.exists() and not dest.exists()
    status, output = invoke("create", ["CREATE", "shift-admin", "shift-supervisor"])
    assert status == 0 and "No restore was performed" in output
    assert original_password not in output
    secret = output.split("One-time recovery key: ")[1].splitlines()[0]
    receipt = hashlib.sha256(path.read_bytes()).hexdigest()
    assert receipt in output and len(secret) == 64
    before = contents(tmp_path)
    fresh = secrets.token_urlsafe(27)
    monkeypatch.setattr(
        cli.console, "_secret", lambda prompt: secret if prompt.startswith("Recovery") else fresh
    )
    status, output = invoke("verify", [receipt])
    assert status == 0 and secret not in output and "No restore was performed" in output
    assert invoke("restore", [receipt, "no"], "--station", str(dest))[0] == 2
    assert not dest.exists()
    status, output = invoke("restore", [receipt, "RESTORE"], "--station", str(dest))
    assert status == 0 and "Isolated restore passed" in output
    assert secret not in output and fresh not in output
    assert contents(tmp_path) == before and vault.protected(dest)
    restored = contents(dest)
    status, output = invoke("status", [receipt], "--station", str(dest))
    assert status == 0 and "Restore confirmed" in output and "Read-only" in output
    for private in (receipt, secret, fresh, "shift-admin", str(dest)):
        assert private not in output
    assert restored == contents(dest)
    assert invoke("status", [receipt])[0] == 2
    with vault.open_station(dest) as (_, state):
        state["events"].pop()
    assert invoke("status", [receipt], "--station", str(dest))[0] == 1


def test_history_preserves_same_timestamp_order_and_snapshot(tmp_path, station, paths):
    users, _ = station
    path, dest, key = paths
    run = history.from_batch(snapshot())
    with access.bind(tmp_path, users["operator"]):
        for char in "f2b":
            history.append(tmp_path, replace(run, run_id=char * 32))
        page = history.browse(tmp_path)
    assert [r.run_id[:1] for r in page.runs] == ["b", "2", "f"]
    point = create(tmp_path, users, path, key)
    assert point.inventory.runs == 3 and not point.inventory.links
    new = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, point.fingerprint, new, confirmed=True)
    admin = access.login(dest, "shift-admin", new)
    access.provision(dest, admin, "drill-reader", "reader", new)
    with access.bind(dest, access.login(dest, "drill-reader", new)):
        assert history.browse(dest) == page


def test_present_store_cannot_claim_absence(tmp_path, station, paths, monkeypatch):
    users, _ = station
    path, _, key = paths
    record(tmp_path, users)
    with access.bind(tmp_path, users["operator"]):
        original(tmp_path)
    with (
        vault.open_station(tmp_path) as (db, state),
        vault.payload(db, state, "history", False) as (memory, _),
    ):
        memory.execute("PRAGMA user_version=0")
        vault._store(db, state, "history", memory.serialize())
    before = contents(tmp_path)
    monkeypatch.setattr(backup, "_write", lambda *a: pytest.fail("Invalid version reached writer"))
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    assert contents(tmp_path) == before and not list(path.parent.iterdir())
