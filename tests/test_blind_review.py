"""Separate, restricted sessions for generated regions. No AI or real cases."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields

import pytest
from test_inspection_access import station as station
from test_lot_recurrence import record
from test_reinspection import archive
from test_root_cause import SUSPECT
from test_visual_store import clock as clock
from test_visual_store import visual

from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference import visual_store as store

DENT = manual.Observation("Dent", "Major")
CRACK = manual.Observation("Crack", "Minor")


def participants(root, station):
    users, pw = station
    sessions = []
    for alias in ("review-1", "review-2"):
        access.provision(root, users["administrator"], alias, "operator", pw)
        sessions.append(access.login(root, alias, pw, blind=True))
    return sessions


def assign(root, users, paired=True):
    with access.bind(root, users["operator"]):
        key = archive(root)
    with access.bind(root, users["supervisor"]):
        token = store.inventory(root).token
        blind.request(root, key, token, paired=paired, permitted=True)
    return key


def save(root, offer, obs=DENT):
    return blind.commit(root, offer.token, obs, unexposed=True, confirmed=True)


def test_separate_commits_and_no_source_or_repeated_reviewer(tmp_path, station):
    users, pw = station
    key = assign(tmp_path, users)
    one, two = participants(tmp_path, station)
    for role in ("reader", "administrator", "researcher"):
        with pytest.raises(access.Denied):
            access.login(tmp_path, "shift-" + role, pw, blind=True)
    for role in ("operator", "supervisor"):
        with access.bind(tmp_path, access.login(tmp_path, "shift-" + role, pw, blind=True)):
            assert blind.offer(tmp_path) is None
    with access.bind(tmp_path, one):
        task = blind.offer(tmp_path)
        assert [f.name for f in fields(task)] == ["token", "identifier", "region"]
        assert not task.region.info and task.region.mode == "RGB"
        assert not blind.offer(tmp_path, (task.identifier,))
        with pytest.raises(store.StorageError):
            blind.reveal(tmp_path, task.token)
        for unseen, confirmed in [(False, True), (True, False), (1, True)]:
            with pytest.raises(store.StorageError):
                blind.commit(tmp_path, task.token, DENT, unexposed=unseen, confirmed=confirmed)
        receipt = save(tmp_path, task)
        assert blind.reveal(tmp_path, receipt) is None and not blind.offer(tmp_path)
        with pytest.raises(store.StorageError):
            save(tmp_path, task)
    with access.bind(tmp_path, users["supervisor"]):
        result = blind.results(tmp_path)[key]
        assert result.outcome == blind.PENDING and result.answers == ()
        assert store.inventory(tmp_path).schema_version == 1011
    with access.bind(tmp_path, two):
        with pytest.raises(store.StorageError):
            blind.reveal(tmp_path, receipt)
        new = blind.offer(tmp_path)
        assert new.token != task.token and new.identifier == task.identifier
        assert not blind.offer(tmp_path, (task.identifier,))
        record_id = save(tmp_path, new, CRACK)
        observed = blind.reveal(tmp_path, record_id)
        assert observed.observations == (DENT, CRACK) and observed.model
        assert blind.offer(tmp_path) is None
    with access.bind(tmp_path, one):
        assert blind.reveal(tmp_path, receipt).observations == (DENT, CRACK)
        with pytest.raises(store.StorageError):
            blind.reveal(tmp_path, record_id)
    with access.bind(tmp_path, users["supervisor"]):
        result = blind.results(tmp_path)[key]
        assert result.outcome == blind.DIFFERENT
        assert [a.actor for a in result.answers] == ["review-1", "review-2"]
        with pytest.raises(store.StorageError):
            blind.request(
                tmp_path, key, store.inventory(tmp_path).token, paired=False, permitted=True
            )
    events = access.activity(tmp_path, users["administrator"])
    assert sum(e[2:4] == ("visual.blind_commit", "ok") for e in events) == 2


def test_scope_and_current_access(tmp_path, station):
    users, pw = station
    one, _ = participants(tmp_path, station)
    assign(tmp_path, users)
    for token in users.values():
        with access.bind(tmp_path, token), pytest.raises(access.Denied):
            blind.offer(tmp_path)
    for role in ("operator", "reader", "administrator", "researcher"):
        with access.bind(tmp_path, users[role]), pytest.raises(access.Denied):
            blind.results(tmp_path)
    with access.bind(tmp_path, one):
        assert access.dashboard_role(tmp_path) == "blind" and not access.can("view")
        for fn in (
            store.inventory,
            manual.cases,
            blind.results,
            access.backup_status,
            access.recheck,
        ):
            with pytest.raises(access.Denied):
                fn(tmp_path)
        with pytest.raises(access.Denied):
            access.change_password(tmp_path, one, pw)
        with pytest.raises(access.Denied):
            access.session_action("export", "blind")
        task = blind.offer(tmp_path)
        access.disable(tmp_path, users["administrator"], "review-1")
        with pytest.raises(access.Denied):
            save(tmp_path, task)


def test_no_owner_untraced_or_implicit_enrollment(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["supervisor"]):
        key = store.save(tmp_path, visual(), permitted=True)
        for paired, permitted in [(True, True), (1, False)]:
            with pytest.raises(store.StorageError):
                blind.request(
                    tmp_path,
                    key,
                    store.inventory(tmp_path).token,
                    paired=paired,
                    permitted=permitted,
                )
        assert store.inventory(tmp_path).schema_version == 1
    with pytest.raises(access.Denied):
        blind.request(tmp_path, key, None, paired=True, permitted=True)


def test_concurrent_single_review_and_expiry(tmp_path, station, clock):
    users, _ = station
    key = assign(tmp_path, users, False)
    actors = participants(tmp_path, station)
    with access.bind(tmp_path, actors[0]):
        task = blind.offer(tmp_path)

    def try_save(handle):
        with access.bind(tmp_path, handle):
            try:
                receipt = save(tmp_path, task)
            except store.StorageError:
                return False
            assert blind.reveal(tmp_path, receipt).observations == (DENT,)
            return True

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sum(pool.map(try_save, actors)) == 1
    with access.bind(tmp_path, users["supervisor"]):
        clock(30)
        assert blind.results(tmp_path)[key].outcome == blind.SINGLE
        clock(90)
        assert blind.results(tmp_path) == {}


def test_incomplete_pairs_close_at_crop_expiry_and_delete_with_parent(tmp_path, station, clock):
    users, _ = station
    first, second = participants(tmp_path, station)
    key = assign(tmp_path, users)
    with access.bind(tmp_path, first):
        save(tmp_path, blind.offer(tmp_path))
    with access.bind(tmp_path, second):
        task = blind.offer(tmp_path)
        clock(30)
        with pytest.raises(store.StorageError):
            save(tmp_path, task)
        assert blind.offer(tmp_path) is None
    with access.bind(tmp_path, users["supervisor"]):
        assert blind.results(tmp_path)[key] == blind.Result(blind.CLOSED, (), True)
        store.remove(tmp_path, store.inventory(tmp_path).token, key, confirmed=True)
        assert not blind.results(tmp_path)


@pytest.mark.parametrize("first", ["request", "cause"])
def test_schema_coexists_with_assessments_and_other_views(tmp_path, station, first):
    users, _ = station
    one, two = participants(tmp_path, station)
    with access.bind(tmp_path, users["supervisor"]):
        key = record(tmp_path, "A", 1)
        if first == "request":
            blind.request(
                tmp_path, key, store.inventory(tmp_path).token, paired=True, permitted=True
            )
        store.investigate(
            tmp_path, key, store.inventory(tmp_path).token, SUSPECT, acknowledged=True
        )
        if first == "cause":
            blind.request(
                tmp_path, key, store.inventory(tmp_path).token, paired=True, permitted=True
            )
        other = record(tmp_path, "A", 1)
        blind.request(tmp_path, other, store.inventory(tmp_path).token, paired=True, permitted=True)
        assert store.inventory(tmp_path).schema_version == 1111
    for actor in (one, two):
        with access.bind(tmp_path, actor):
            save(tmp_path, blind.offer(tmp_path))
            assert not blind.offer(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        assert blind.results(tmp_path)[key].outcome == blind.MATCH
        assert blind.results(tmp_path)[other].outcome == blind.PENDING


@pytest.mark.parametrize(
    "other,expected",
    [
        (manual.Observation("Dent", "Minor"), blind.SEVERITY),
        (manual.Observation(manual.UNCERTAIN, "Undetermined"), blind.UNCERTAIN),
        (manual.Observation("Dent", "Undetermined"), blind.UNCERTAIN),
        (manual.Observation(manual.CLEAR, "None"), blind.DIFFERENT),
    ],
)
def test_comparison_categories(other, expected):
    review = blind._Review(
        "issuer", 1, 2, (blind.Answer("first", 1, DENT), blind.Answer("next", 2, other))
    )
    assert blind._outcome(review, True) == expected
