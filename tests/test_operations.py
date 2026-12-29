"""Operations projections over generated observations and isolated Windows profiles."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from shutil import copyfile
from uuid import uuid4

import pytest
from test_follow_up import OPEN, RESOLVED, REVIEW, S, change
from test_inspection_access import station as station
from test_manual_inspection import add as manual_case
from test_reporting import snapshot
from test_traceability import ITEM, OTHER
from test_visual_store import add
from test_visual_store import clock as clock

from factoryvision import inspection_accounts as cli
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as manual
from factoryvision.inference import operations as ops
from factoryvision.inference import visual_store as store


def test_empty_owner_no_new_storage(tmp_path):
    assert access.dashboard_role(tmp_path) == "owner"
    assert not ops.assignments(tmp_path).jobs
    assert ops.reviews(tmp_path).median_seconds is None
    assert all(not w.runs and not w.limited for w in ops.trends(tmp_path))
    assert not list(tmp_path.iterdir())


def test_trend_boundaries_inputs_flags_and_item_coverage(tmp_path, monkeypatch):
    end = datetime(2026, 1, 25, 11, 45, tzinfo=UTC)

    class Clock:
        @staticmethod
        def now(tz):
            return end

    monkeypatch.setattr(ops, "datetime", Clock)
    base = history.from_batch(snapshot())
    extra = history.from_batch(snapshot("cashew", "spatial_mean"))

    def put(days, run=base, links=None):
        value = replace(
            run,
            run_id=uuid4().hex,
            recorded=(end - timedelta(days=days)).isoformat(timespec="microseconds"),
        )
        history.append(tmp_path, value, production=links)

    for days in [-1, 0, 14, 15]:
        put(days)
    (m,) = base.measurements
    pair = replace(base, measurements=(m, replace(m, image_id="Image 003")), rejected=1)
    put(7, pair, {"Image 001": ITEM, "Image 003": OTHER})
    put(
        2,
        replace(base, workflow="Compare", measurements=(m, *extra.measurements)),
        {"Image 001": ITEM},
    )
    put(1)
    recent, prior = ops.trends(tmp_path)
    assert recent.start == prior.end and recent.end == end and prior.runs == 1
    assert (recent.runs, recent.inputs, recent.results, recent.traced, recent.items) == (
        3,
        4,
        5,
        3,
        1,
    )
    flags = [m.flag] * 4 + [extra.measurements[0].flag]
    assert recent.flags == flags.count(True) and recent.assessed == len(flags) - flags.count(None)
    assert not prior.traced and not recent.limited
    monkeypatch.setattr(ops, "LIMIT", 2)
    recent, prior = ops.trends(tmp_path)
    assert recent.limited and not prior.limited and recent.inputs == 2


def test_queue_assignment_order_expiry_and_reopening_count(tmp_path, clock):
    old, later, unassigned = [add(tmp_path) for _ in range(3)]
    for plan in [OPEN, REVIEW, RESOLVED, replace(OPEN, state=S.REOPENED)]:
        change(tmp_path, old, plan)
    change(tmp_path, later, replace(OPEN, due=OPEN.due + timedelta(days=2), team=5))
    clock(2)
    q = ops.assignments(tmp_path)
    assert (q.pending, q.overdue, q.triage, q.reopened) == (2, 1, 1, 1)
    assert [job.key for job in q.jobs] == [old, later, unassigned]
    assert q.teams == (("Team 7", 1, 1), ("Team 5", 1, 0))
    clock(90)
    assert not ops.assignments(tmp_path).jobs


def test_manual_wait_observations_and_no_self_review(tmp_path, station, monkeypatch):
    users, _ = station
    start = manual._now()
    monkeypatch.setattr(manual, "_now", lambda: start)
    with access.bind(tmp_path, users["operator"]):
        key = manual_case(tmp_path, request_review=True)
    with access.bind(tmp_path, users["supervisor"]):
        manual_case(tmp_path, request_review=True)
        q = ops.reviews(tmp_path)
        assert q.pending == q.observations == 2 and [j.key for j in q.jobs] == [key]
        case = next(x for x in manual.cases(tmp_path) if x.key == key)
        monkeypatch.setattr(manual, "_now", lambda: start + 125_000_000)
        manual.second_review(tmp_path, key, case.version, case.first, confirmed=True)
        q = ops.reviews(tmp_path)
        assert q.pending == 1 and not q.jobs and q.completed == 1 and q.observations == 3
        assert q.median_seconds == 125
        monkeypatch.setattr(manual, "_now", lambda: start + manual.PHOTO)
        assert not ops.reviews(tmp_path).pending


def test_researcher_projections_and_live_revocation(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["researcher"]):
        assert access.dashboard_role(tmp_path) == "researcher" and not access.can("run")
        assert len(ops.evidence(tmp_path, "cashew")) == 4
        assert len(ops.evidence(tmp_path, "metalparts")) == 2
        for read in (
            manual.cases,
            store.inventory,
            history.browse,
            access.backup_status,
            manual.expire,
            store.expire,
            access.recheck,
        ):
            with pytest.raises(access.Denied):
                read(tmp_path)
        with (
            pytest.raises(access.Denied),
            access.storage(tmp_path, "history", "evidence", "", False, None),
        ):
            pytest.fail("A registry grant cannot open a station record")
        for action in ("view", "record", "run", "assign", "export", "review", "delete"):
            with pytest.raises(access.Denied):
                access.require(tmp_path, action)
        with pytest.raises(access.Denied):
            ops.evidence(tmp_path, "unlisted")
        access.disable(tmp_path, users["administrator"], "shift-researcher")
        with pytest.raises(access.Denied):
            ops.evidence(tmp_path, "cashew")


@pytest.mark.parametrize("role", ["reader", "operator", "researcher", "administrator"])
def test_supervision_denied_even_with_direct_call(tmp_path, station, role):
    users, _ = station
    with access.bind(tmp_path, users[role]):
        for fn in (ops.trends, ops.reviews, ops.assignments):
            with pytest.raises(access.Denied):
                fn(tmp_path)
    with pytest.raises(access.Denied):
        access.dashboard_role(tmp_path)


def cold_pair(root):
    directory = root / "separate"
    (directory / vault.DIRECTORY).mkdir(parents=True)
    for name in (vault.FILE, vault.MARKER):
        copyfile(root / name, directory / name)
    return directory


@pytest.mark.parametrize("problem", ["missing", "sidecar", "marker", "data", "self", "role"])
def test_cold_pair_requires_both_independent_files_and_admin(tmp_path, station, problem):
    users, password = station
    copy = cold_pair(tmp_path)
    if problem == "missing":
        copy = tmp_path / "absent"
    elif problem == "sidecar":
        (copy / vault.FILE).with_suffix(".sqlite3-wal").touch()
    elif problem == "marker":
        (copy / vault.MARKER).write_bytes(bytes(32))
    elif problem == "data":
        data = (copy / vault.FILE).read_bytes()
        (copy / vault.FILE).write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    elif problem == "self":
        copy = tmp_path
    with pytest.raises(access.Denied):
        access.login(
            tmp_path, "shift-reader" if problem == "role" else "shift-admin", password, backup=copy
        )
    with access.bind(tmp_path, users["supervisor"]):
        assert access.backup_status(tmp_path) is None


def test_admin_console_prelogin_match_and_subsequent_changes(
    tmp_path, station, monkeypatch, capsys
):
    users, password = station
    copy = cold_pair(tmp_path)
    original = (copy / vault.FILE).read_bytes()
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli.sys, "argv", ["inspection_accounts", "verify-backup"])
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True)
    fields = iter([str(copy), "shift-admin"])
    monkeypatch.setattr("builtins.input", lambda *a: next(fields))
    monkeypatch.setattr(cli.getpass, "getpass", lambda prompt: password)
    assert cli.main() == 0
    assert (copy / vault.FILE).read_bytes() == original
    assert (tmp_path / vault.FILE).read_bytes() != original
    with access.bind(tmp_path, users["reader"]):
        stamp, changed = access.backup_status(tmp_path)
        assert stamp and not changed
    with access.bind(tmp_path, users["operator"]):
        manual_case(tmp_path)
        assert access.backup_status(tmp_path) == (stamp, True)
    fields = iter([str(copy), "shift-admin"])
    assert cli.main() == 2
    output = capsys.readouterr()
    assert password not in output.out + output.err and str(copy) not in output.out + output.err
    with vault.open_station(tmp_path) as (_, state):
        state["backup_matched"] = stamp + 99999
    with access.bind(tmp_path, users["reader"]):
        assert access.backup_status(tmp_path) is None


def test_stale_action_committing_expiry_marks_copy_old(tmp_path, station, clock):
    users, password = station
    with access.bind(tmp_path, users["supervisor"]):
        key = add(tmp_path)
        token = store.inventory(tmp_path).token
        admin = access.login(tmp_path, "shift-admin", password, backup=cold_pair(tmp_path))
        access.logout(admin)
        assert not access.backup_status(tmp_path)[1]
        clock(30)
        with pytest.raises(store.StorageError):
            store.pin(tmp_path, token, key, confirmed=True)
        assert access.backup_status(tmp_path)[1]
