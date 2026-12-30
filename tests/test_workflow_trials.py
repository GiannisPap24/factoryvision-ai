"""Cross-workflow trials on temporary, enrolled stations with generated fixtures only."""

from dataclasses import replace

import pytest
from test_blind_review import CRACK, DENT, assign, participants, save
from test_inspection_access import station as station
from test_lot_recurrence import FULL, record
from test_manual_inspection import add
from test_reinspection import DECISION, original, picture
from test_reporting import snapshot
from test_root_cause import SUSPECT
from test_traceability import ITEM, LABEL, OTHER, matches

from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_history as history
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import lot_recurrence as lot
from factoryvision.inference import manual_store as manual
from factoryvision.inference import traceability as trace
from factoryvision.inference import visual_store as visual


def test_traced_repair_two_lots_and_separate_blind_pair(tmp_path, station):
    users, password = station
    worker = access.login(tmp_path, "shift-operator", password, blind=True)
    first, second = participants(tmp_path, station)
    # A different account saves the visual fixture. Neither may review their own item.
    access.provision(tmp_path, users["administrator"], "fixture-reader", "operator", password)
    author = access.login(tmp_path, "fixture-reader", password)
    code = trace.scan(LABEL, "QR")
    after = trace.scan(
        "00012", "Barcode", context=("gear.2", "LOT-007", "LINE_3", "PM", "Q1", "FRONT")
    )
    assert code.item == after.item == ITEM.item
    with access.bind(tmp_path, users["operator"]):
        key = add(
            tmp_path, payload=picture(), production=code, request_review=True, observation=DENT
        )
    with access.bind(tmp_path, users["supervisor"]):
        (case,) = manual.cases(tmp_path)
        manual.second_review(tmp_path, key, case.version, DENT, confirmed=True)
    with access.bind(tmp_path, users["operator"]):
        (case,) = manual.cases(tmp_path)
        manual.reinspect(
            tmp_path, key, case.version, picture(False), replace(DECISION, production=after)
        )
        (case,) = manual.cases(tmp_path)
        manual.investigate(tmp_path, key, case.version, SUSPECT, acknowledged=True)
    with access.bind(tmp_path, author):
        main = record(tmp_path, code.lot, 1, serial=code.serial)
        record(tmp_path, code.lot, 1, serial=code.serial)
        other = record(tmp_path, "LOT-008", 2, serial=code.serial)
    with access.bind(tmp_path, users["supervisor"]):
        (case,) = manual.cases(tmp_path)
        assert case.first == case.second == DENT
        assert case.production.trace == code and case.repair.production == after
        assert case.causes[-1].finding == SUSPECT
        assert len(matches(tmp_path, trace.Query(*code.item))) == 3
        view = lot.inventory(tmp_path)
        (setup,) = lot.options(view.entries)
        lots = (code.lot, "LOT-008")
        planned = lot.plan(view.entries, setup, lots)
        assert sum(r.reason == lot.REPEAT for r in planned) == 1
        boxes = {r.key: FULL for r in planned if r.reason == lot.PENDING}
        assert len(boxes) == 2 and other in boxes
        with pytest.raises(ValueError):
            lot.compare(tmp_path, view.token, setup, lots, boxes, independent=False)
        groups = lot.compare(tmp_path, view.token, setup, lots, boxes, independent=True)
        assert [(g.items, g.usable, g.counts[0]) for g in groups] == [(1, 1, 1)] * 2
        blind.request(tmp_path, main, view.token, paired=True, permitted=True)
    with access.bind(tmp_path, worker):
        assert blind.offer(tmp_path) is None
    with access.bind(tmp_path, first):
        receipt = save(tmp_path, blind.offer(tmp_path), DENT)
        assert blind.reveal(tmp_path, receipt) is None
    with access.bind(tmp_path, users["supervisor"]):
        assert blind.results(tmp_path)[main].answers == ()
    with access.bind(tmp_path, second):
        receipt = save(tmp_path, blind.offer(tmp_path), CRACK)
        assert blind.reveal(tmp_path, receipt).observations == (DENT, CRACK)
    with access.bind(tmp_path, users["supervisor"]):
        assert blind.results(tmp_path)[main].outcome == blind.DIFFERENT
        assert manual.cases(tmp_path) == (case,)
        current = lot.inventory(tmp_path)
        assert lot.compare(tmp_path, current.token, setup, lots, boxes, independent=True) == groups


@pytest.mark.parametrize("role", ["manual", "second", "repair", "cause", "history"])
def test_new_participation_invalidates_an_open_blind_task(tmp_path, station, role):
    users, password = station
    key = assign(tmp_path, users)
    access.provision(tmp_path, users["administrator"], "tester", "supervisor", password)
    reviewer = access.login(tmp_path, "tester", password, blind=True)
    participant = access.login(tmp_path, "tester", password)
    with access.bind(tmp_path, users["operator"]):
        source = original(tmp_path, requested=True)
    with access.bind(tmp_path, participant):
        # Identical serial in another lot is a different product instance.
        add(tmp_path, production=replace(OTHER, lot="OTHER"))
    with access.bind(tmp_path, reviewer):
        task = blind.offer(tmp_path)
        assert task is not None
    with access.bind(tmp_path, participant):
        case = next(c for c in manual.cases(tmp_path) if c.key == source)
        if role == "manual":
            add(tmp_path, production=OTHER)
        elif role == "second":
            manual.second_review(tmp_path, source, case.version, DENT, confirmed=True)
        elif role == "repair":
            manual.reinspect(tmp_path, source, case.version, picture(False), DECISION)
        elif role == "cause":
            manual.investigate(tmp_path, source, case.version, SUSPECT, acknowledged=True)
        else:
            history.append(
                tmp_path, history.from_batch(snapshot()), production={trace.SINGLE: OTHER}
            )
    with access.bind(tmp_path, reviewer):
        with pytest.raises(visual.StorageError):
            save(tmp_path, task)
        assert blind.offer(tmp_path) is None
        with pytest.raises(access.Denied):
            manual.cases(tmp_path)
        with pytest.raises(access.Denied):
            history.browse(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        assert blind.results(tmp_path)[key] == blind.Result(blind.PENDING, (), True)
    events = access.activity(tmp_path, users["administrator"])
    assert not any(e[2:4] == ("visual.blind_commit", "ok") for e in events)


@pytest.mark.parametrize(
    "kind,statement",
    [
        ("manual", "UPDATE fv_trace SET operator=NULL"),
        ("manual", "UPDATE manual_cases SET reviewed=saved,reviewer='missing'"),
        ("manual", "PRAGMA user_version=1011"),
        ("history", "UPDATE fv_trace SET operator='missing'"),
        ("history", "UPDATE fv_trace SET operator=NULL"),
    ],
)
def test_inconsistent_attribution_refuses_selection_and_commit(tmp_path, station, kind, statement):
    users, _ = station
    key = assign(tmp_path, users)
    reviewer, _ = participants(tmp_path, station)
    with access.bind(tmp_path, users["operator"]):
        if kind == "manual":
            original(tmp_path)
        else:
            history.append(
                tmp_path, history.from_batch(snapshot()), production={trace.SINGLE: ITEM}
            )
    with access.bind(tmp_path, reviewer):
        task = blind.offer(tmp_path)
        assert task is not None
    with (
        vault.open_station(tmp_path) as (outer, state),
        vault.payload(outer, state, kind, False) as (db, _),
    ):
        db.execute(statement)
        if statement.startswith("PRAGMA"):
            db.execute("UPDATE manual_cases SET version=version")
    with access.bind(tmp_path, reviewer):
        with pytest.raises(visual.StorageError):
            save(tmp_path, task)
        with pytest.raises(visual.StorageError):
            blind.offer(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        assert not blind.results(tmp_path)[key].answers


def test_prior_view_bridges_codes_but_unrelated_reviewers_still_qualify(tmp_path, station):
    users, pw = station
    first, second = participants(tmp_path, station)
    participant = access.login(tmp_path, "review-1", pw)
    with access.bind(tmp_path, participant):
        add(tmp_path, production=OTHER)
    with access.bind(tmp_path, users["operator"]):
        record(tmp_path, ITEM.lot, 18, serial=ITEM.serial)
        record(tmp_path, "B", 18, serial="Z")
        key = record(tmp_path, "B", 25, serial="Z")
    with access.bind(tmp_path, users["supervisor"]):
        blind.request(tmp_path, key, visual.inventory(tmp_path).token, paired=False, permitted=True)
    with access.bind(tmp_path, first):
        assert blind.offer(tmp_path) is None
    access.disable(tmp_path, users["administrator"], "review-1")
    with access.bind(tmp_path, second):
        assert blind.offer(tmp_path) is not None
