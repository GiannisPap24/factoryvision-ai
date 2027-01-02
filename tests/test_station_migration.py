"""Two disposable local folders exercise the transport. No physical host assertion."""

import io
import os
import secrets
import sys
from contextvars import Context
from dataclasses import replace

import pytest

from factoryvision import station_migration as cli
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import station_migration as migration

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows station protection")


def test_build_id_covers_accessibility_script(tmp_path, monkeypatch):
    root = tmp_path / "factoryvision"
    (root / "app").mkdir(parents=True)
    (root / "inference").mkdir()
    monkeypatch.setattr(migration, "__file__", str(root / "inference" / "station_migration.py"))
    helper = root / "app" / "widget_accessibility.js"
    helper.write_bytes(b"// first build")
    original = migration.build_id()
    helper.write_bytes(b"// other build")
    assert migration.build_id() != original


def files(root):
    return [(root / name).read_bytes() for name in (vault.FILE, vault.MARKER)]


@pytest.fixture
def prepared(tmp_path):
    source = tmp_path / "source"
    dest = tmp_path / "destination"
    folder = tmp_path / "held"
    folder.mkdir()
    path = folder / "demo.fvi5"
    key = secrets.token_bytes(32)
    point = migration.prepare(source, path, key, confirmed=True)
    return source, dest, (path, key, point.transfer), point


@pytest.fixture
def passwords():
    return secrets.token_urlsafe(27), secrets.token_urlsafe(27)


def test_locked_receive_and_handover(prepared, passwords, monkeypatch):
    source, dest, args, point = prepared
    before = files(source)
    raw = args[0].read_bytes()
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    assert copy == replace(point, destination=copy.destination)
    assert copy.destination and not copy.handover and files(dest)[1] != before[1]
    with vault.open_station(dest, readonly=True) as (_, state):
        assert not any(u["enabled"] for u in state["accounts"].values())
    # A locked sign-in stops before credential checks, including their audit and counters.
    received = files(dest)
    with monkeypatch.context() as patch:
        patch.setattr(access.passwords, "_derive", lambda *_: pytest.fail("password checked"))
        for alias, password in zip(("drill-admin", "drill-reader"), passwords, strict=True):
            with pytest.raises(access.Denied):
                access.login(dest, alias, password)
            assert files(dest) == received
    accepted = migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert accepted.handover and accepted == replace(copy, handover=accepted.handover)
    admin = access.login(dest, "drill-admin", passwords[0])
    with pytest.raises(access.Denied):
        access.login(dest, "drill-reader", secrets.token_urlsafe(27))
    assert access.activity(dest, admin)[0][1:4] == ("-", "login", "denied")
    with vault.open_station(dest, readonly=True) as (_, state):
        assert state["accounts"]["drill-reader"]["failures"] == 1
    reader = access.login(dest, "drill-reader", passwords[1])
    assert sorted(a for a, _, enabled in access.roster(dest, admin) if enabled) == [
        "drill-admin",
        "drill-reader",
    ]
    with access.bind(dest, reader):
        (case,) = manual.cases(dest)
        assert case.production.trace.lot == "TRAINING"
        assert case.author == "drill-operator" and case.reviewer == "drill-supervisor"
        with pytest.raises(access.Denied):
            access.require(dest, "export")
    assert access.activity(dest, admin)[0][1:4] == ("drill-reader", "export", "denied")
    access.logout(reader)
    access.logout(admin)
    assert files(source) == before and args[0].read_bytes() == raw


def locked(dest):
    with vault.open_station(dest, readonly=True) as (_, state):
        assert not any(user["enabled"] for user in state["accounts"].values())
        assert state["migration"]["phase"] == "locked"
        assert not any(e[2] == "migration.handover" for e in state["events"])


def test_refuse_source_reuse_existing_paths_and_restore_shortcut(prepared, passwords):
    source, dest, args, point = prepared
    path, key, _ = args
    before = files(source)
    raw = path.read_bytes()
    for folder, file, confirmed in [
        (source, path.with_name("second.fvi5"), True),
        (dest, path, True),
        (dest, path.with_name("denied.fvi5"), 1),
        (dest, dest.parent / "sibling.fvi5", True),
    ]:
        with pytest.raises(backup.Unavailable):
            migration.prepare(folder, file, key, confirmed=confirmed)
    assert backup.verify(path, key, point.fingerprint).inventory.manual_cases == 1
    with pytest.raises(backup.Unavailable):
        backup.restore(dest, path, key, point.fingerprint, passwords[0], confirmed=True)
    with pytest.raises(backup.Unavailable):
        migration.receive(source, *args, *passwords, confirmed=True)
    assert files(source) == before and path.read_bytes() == raw and not dest.exists()


def test_no_foreign_archive_key_build_password_or_expired_receive(prepared, passwords, monkeypatch):
    _, dest, args, point = prepared
    path, key, transfer = args

    def rejected(data=args, creds=passwords, confirmed=True):
        with pytest.raises(backup.Unavailable):
            migration.receive(dest, *data, *creds, confirmed=confirmed)
        assert not dest.exists()

    rejected(confirmed=False)
    rejected(creds=(passwords[0], passwords[0]))
    rejected(creds=("short", passwords[1]))
    rejected(data=(path, key, "a" * 64))
    rejected(data=(path, secrets.token_bytes(32), transfer))
    damaged = path.with_name("partial.fvi5")
    damaged.write_bytes(path.read_bytes()[:-32])
    rejected(data=(damaged, key, transfer))
    with monkeypatch.context() as patch:
        patch.setattr(migration, "build_id", lambda: "b" * 64)
        rejected()
    monkeypatch.setattr(backup, "_now", lambda: point.deadline)
    rejected()


def test_ordinary_copy_is_not_a_migration(prepared, passwords, monkeypatch, tmp_path):
    _, dest, args, _ = prepared
    path, key, _ = args
    ordinary = path.with_name("ordinary.fvi5")
    root = tmp_path / "normal"
    root.mkdir()
    admin, supervisor = migration._seed(root)
    with vault.open_station(root) as (_, state):
        state["events"].pop()
    summary = backup.create(root, admin, supervisor, ordinary, key)
    transfer = migration._receipt(migration.build_id(), summary).transfer
    monkeypatch.setattr(backup, "_stage", lambda *a: pytest.fail("ordinary data reached writer"))
    with pytest.raises(backup.Unavailable):
        migration.receive(dest, ordinary, key, transfer, *passwords, confirmed=True)
    assert not dest.exists()


def test_wrong_target_source_confirmation_and_password(prepared, passwords):
    source, dest, args, _ = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    before = files(source)
    for folder, code, confirmed in (
        (source, copy.destination, True),
        (dest, "a" * 32, True),
        (dest, copy.destination, False),
        (dest, copy.destination, 1),
    ):
        with pytest.raises(backup.Unavailable):
            migration.handover(folder, *args, code, *passwords, confirmed=confirmed)
    assert files(source) == before
    for wrong in [
        (secrets.token_urlsafe(27), passwords[1]),
        (passwords[0], secrets.token_urlsafe(27)),
    ]:
        with pytest.raises(backup.Unavailable):
            migration.handover(dest, *args, copy.destination, *wrong, confirmed=True)
        locked(dest)
    with vault.open_station(dest, readonly=True) as (_, state):
        assert state["migration"]["pending"]["drill-reader"]["failures"] == 1
        assert state["events"][-1][1:4] == ["-", "login", "denied"]
    with pytest.raises(backup.Unavailable):
        migration.receive(dest, *args, *passwords, confirmed=True)
    assert migration.handover(dest, *args, copy.destination, *passwords, confirmed=True).handover


def test_interrupted_receipt_keeps_roster_off_and_retry_is_separate(
    prepared, passwords, monkeypatch
):
    source, dest, args, _ = prepared
    before = files(source)
    with monkeypatch.context() as patch:

        def fail(*args):
            raise OSError("fabricated storage fault")

        # Fail during durable readback, after both authenticated loads.
        patch.setattr(migration.snapshot, "capture", fail)
        with pytest.raises(backup.Unavailable):
            migration.receive(dest, *args, *passwords, confirmed=True)
    with vault.open_station(dest, readonly=True) as (_, state):
        assert not any(u["enabled"] for u in state["accounts"].values())
    with pytest.raises(backup.Unavailable):
        migration.receive(dest, *args, *passwords, confirmed=True)
    assert migration.receive(
        dest.with_name("new-target"), *args, *passwords, confirmed=True
    ).destination
    assert files(source) == before


@pytest.mark.parametrize("damage", ["audit", "payload", "expiry", "change-role"])
def test_recheck_before_handover(prepared, passwords, monkeypatch, damage):
    _, dest, args, point = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    with vault.open_station(dest) as (db, state):
        if damage == "audit":
            state["events"][0][3] = "denied"
        elif damage == "payload":
            db.execute("DELETE FROM sealed WHERE kind LIKE 'manual-region-%'")
        elif damage == "change-role":
            state["migration"]["pending"]["drill-reader"]["role"] = "supervisor"
        else:
            monkeypatch.setattr(backup, "_now", lambda: point.deadline)
    before = files(dest)
    with pytest.raises(backup.Unavailable):
        migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert files(dest) == before
    locked(dest)


def test_interruption_after_both_signins_never_exposes_pending_accounts(
    prepared, passwords, monkeypatch
):
    _, dest, args, _ = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    bound = []

    def interrupt(root, admin, reader):
        bound.extend([admin, reader])
        with pytest.raises(access.Denied):
            Context().run(access.identity, root, reader)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(migration, "_exercise", interrupt)
        with pytest.raises(KeyboardInterrupt):
            migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert access._TRIAL.get() is None
    locked(dest)
    for handle in bound:
        with pytest.raises(access.Denied):
            access.identity(dest, handle)
    with pytest.raises(access.Denied):
        access.login(dest, "drill-admin", passwords[0])
    done = migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    repeated = migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert repeated == done
    with vault.open_station(dest, readonly=True) as (_, state):
        assert sum(e[2] == "migration.handover" for e in state["events"]) == 1
        assert "pending" not in state["migration"]
        assert any(e[1:4] == ["drill-reader", "export", "denied"] for e in state["events"])
        assert any(e[1:4] == ["drill-admin", "manual.view", "denied"] for e in state["events"])


@pytest.mark.parametrize("suffix", ["-journal", "-wal", "-shm"])
def test_sidecar_prevents_handover_even_with_both_ids(prepared, passwords, suffix):
    _, dest, args, _ = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    before = files(dest)
    database = dest / vault.FILE
    sidecar = database.with_name(database.name + suffix)
    evidence = b"interrupted" if suffix == "-journal" else b""
    sidecar.write_bytes(evidence)
    with pytest.raises(vault.Denied), vault.open_station(dest, readonly=True):
        pytest.fail("opened unresolved station")
    with pytest.raises(access.Denied):
        access.login(dest, "drill-reader", passwords[1])
    with pytest.raises(backup.Unavailable):
        migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert files(dest) == before and sidecar.read_bytes() == evidence


@pytest.mark.parametrize("committed", [False, True])
def test_lost_reply_around_activation(prepared, passwords, monkeypatch, committed):
    _, dest, args, _ = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    finish = migration._finish
    lost = None

    def interrupt(*params):
        nonlocal lost
        if committed:
            lost = finish(*params)
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr(migration, "_finish", interrupt)
        with pytest.raises(KeyboardInterrupt):
            migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    with vault.open_station(dest, readonly=True) as (_, state):
        assert state["migration"]["phase"] == ("complete" if committed else "locked")
        assert sum(u["enabled"] for u in state["accounts"].values()) == (2 if committed else 0)
        events = state["events"]
        assert sum(e[2] == "migration.handover" for e in events) == int(committed)
    result = migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert result.handover and (not committed or result == lost)
    with vault.open_station(dest, readonly=True) as (_, state):
        assert state["events"][: len(events)] == events and len(state["events"]) > len(events)
        assert sum(e[2] == "migration.handover" for e in state["events"]) == 1


def test_trial_never_mutates_roster_and_normal_login_fails_closed(prepared, passwords, monkeypatch):
    _, dest, args, _ = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)

    def attempt(root, admin, reader):
        for action in [
            lambda: access.provision(root, admin, "another", "operator", passwords[0]),
            lambda: access.change_password(root, reader, secrets.token_urlsafe(27)),
            lambda: access.disable(root, admin, "drill-reader"),
            lambda: access.login(root, "drill-admin", passwords[0], backup=root),
            lambda: access.roster(root, admin),
        ]:
            with pytest.raises(access.Denied):
                action()
        raise OSError("interrupted")

    monkeypatch.setattr(migration, "_exercise", attempt)
    with pytest.raises(backup.Unavailable):
        migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    locked(dest)
    with vault.open_station(dest) as (_, state):
        assert "another" not in state["accounts"]
        state["accounts"].update(state["migration"]["pending"])
    for alias, pwd in zip(("drill-admin", "drill-reader"), passwords, strict=True):
        with pytest.raises(access.Denied):
            access.login(dest, alias, pwd)


def test_capacity_rollover_at_commit_cannot_activate(prepared, passwords, monkeypatch):
    _, dest, args, _ = prepared
    copy = migration.receive(dest, *args, *passwords, confirmed=True)
    exercise = migration._exercise

    def fill(root, admin, reader):
        exercise(root, admin, reader)
        with vault.open_station(root) as (_, state):
            while len(state["events"]) < access.MAX_EVENTS:
                access._event(state, "-", "login", "denied")

    monkeypatch.setattr(migration, "_exercise", fill)
    with pytest.raises(backup.Unavailable):
        migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    locked(dest)
    before = files(dest)
    with pytest.raises(backup.Unavailable):
        migration.handover(dest, *args, copy.destination, *passwords, confirmed=True)
    assert files(dest) == before
    with vault.open_station(dest, readonly=True) as (_, state):
        assert len(state["events"]) == access.MAX_EVENTS and state["events"][0][2] == "initialize"


def test_interruption_help_needs_no_station(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["migration", "--help"])
    monkeypatch.setattr(cli, "_run", lambda *_: pytest.fail("started migration"))
    with pytest.raises(SystemExit) as exit_info:
        cli.main()
    assert exit_info.value.code == 0
    help_text = capsys.readouterr().out
    assert "Preserve all files" in help_text and "-journal, -wal, -shm" in help_text
    assert "No retry" in help_text and "custodian" in help_text
    assert "new source directory" in help_text and "new directory only" in help_text
    assert "Both recorded IDs alone are insufficient" in help_text
    assert "before password verification" in help_text
    assert "No login event or counter change" in help_text
    assert "Denied role checks are logged separately" in help_text


def test_console_no_pipes_or_revealed_passwords(tmp_path, monkeypatch, passwords):
    class Terminal(io.StringIO):
        def isatty(self):
            return True

    source = tmp_path / "sender"
    dest = tmp_path / "receiver"
    (tmp_path / "out").mkdir()
    path = tmp_path / "out" / "source.fvi5"
    sink = Terminal()
    monkeypatch.setattr(sys, "stderr", sink)
    monkeypatch.setattr(sys, "stdin", sink)
    monkeypatch.setattr(sys, "stdout", io.StringIO())

    def invoke(action, replies, station):
        sink.seek(0)
        sink.truncate()
        lines = iter(replies)
        monkeypatch.setattr(
            sys, "argv", ["migration", action, "--station", str(station), "--file", str(path)]
        )
        monkeypatch.setattr("builtins.input", lambda *_: next(lines))
        code = cli.main()
        output = sink.getvalue()
        assert all(password not in output for password in passwords)
        return code, output

    status, output = invoke("prepare", [], source)
    assert status == 2 and "new source directory" in output and "manual retry" not in output
    monkeypatch.setattr(sys, "stdout", sink)
    assert invoke("prepare", ["NO"], source)[0] == 2
    assert not source.exists()

    def field(output, label):
        return output.split(label + ": ")[1].splitlines()[0]

    monkeypatch.setattr(
        cli.console, "_secret", lambda *_: field(sink.getvalue(), "One-time recovery key")
    )
    status, output = invoke("prepare", ["PREPARE"], source)
    assert status == 0 and "Handover receipt" not in output
    transfer = field(output, "Transfer ID")
    key = field(output, "One-time recovery key")
    first, second = passwords

    def answers(*values):
        secrets_in = iter(values)
        monkeypatch.setattr(cli.console, "_secret", lambda *_: next(secrets_in))

    answers(key, first, second)
    status, output = invoke("receive", [transfer], dest)
    assert status == 2 and "new directory only" in output and "manual retry" not in output
    assert key not in output and transfer not in output
    assert not dest.exists()
    answers(key, first, first, second, second)
    status, output = invoke("receive", [transfer, "RECEIVE"], dest)
    assert status == 0 and "Received and locked" in output and key not in output
    assert "No login event or counter change" in output
    destination = field(output, "Destination ID")
    answers(key, first, second)
    status, output = invoke("handover", [transfer, destination, "NO"], dest)
    assert status == 2 and "Keep the station offline" in output
    assert "For a retry, stop unless" in output
    assert "No retry" in output and "-journal, -wal, -shm" in output
    assert "custodian" in output and "intact, readable" in output
    assert "same station" in output and "After commit it returns the same receipt" in output
    assert all(value not in output for value in (key, transfer, destination, str(dest), str(path)))
    locked(dest)
    answers(key, first, second)
    status, output = invoke("handover", [transfer, destination, "HANDOVER"], dest)
    assert status == 0 and len(field(output, "Handover receipt")) == 64 and key not in output
    assert (
        field(output, "Transfer ID") == transfer and field(output, "Destination ID") == destination
    )


def test_moved_copy_two_receivers_and_expiry_during_handover(prepared, passwords, monkeypatch):
    source, first, args, point = prepared
    before = files(source)
    file, key, transfer = args
    incoming = source.parent / "inbox"
    incoming.mkdir()
    moved = incoming / "renamed.fvi5"
    moved.write_bytes(file.read_bytes())
    second = first.with_name("second")
    local = moved, key, transfer
    a = migration.receive(first, *args, *passwords, confirmed=True)
    b = migration.receive(second, *local, *passwords, confirmed=True)
    assert a.destination != b.destination
    with pytest.raises(backup.Unavailable):
        migration.handover(first, *local, b.destination, *passwords, confirmed=True)
    locked(first)
    exercise = migration._exercise

    def expire(*handles):
        exercise(*handles)
        monkeypatch.setattr(backup, "_now", lambda: point.deadline)

    with monkeypatch.context() as patch:
        patch.setattr(migration, "_exercise", expire)
        with pytest.raises(backup.Unavailable):
            migration.handover(second, *local, b.destination, *passwords, confirmed=True)
    locked(second)
    assert files(source) == before
