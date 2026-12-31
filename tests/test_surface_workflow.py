"""Only human decisions against live case evidence and immutable station instructions."""

import secrets
from dataclasses import replace
from functools import partial

import pytest
from test_blind_review import assign, participants
from test_blind_review import save as save_blind
from test_inspection_access import station as station
from test_inspection_backup import create
from test_inspection_backup import paths as paths
from test_manual_inspection import add
from test_metal_surface import BASE, CLEAR
from test_root_cause import SUSPECT
from test_surface_analytics import CENTER, triple
from test_surface_annotation import LINE, annotated
from test_traceability import ITEM

from factoryvision.app import surface_report
from factoryvision.inference import blind_review as blind
from factoryvision.inference import inspection_access as access
from factoryvision.inference import inspection_backup as backup
from factoryvision.inference import inspection_vault as vault
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_workflow as flow
from factoryvision.inference import visual_store as visual
from factoryvision.inference.surface_annotation import VERDICTS

LIMITS = flow.Limits("QA-A1", 1, "Major", 10000)


def decision(action, code=None):
    return flow.Decision(action, flow.REASONS[action][0], code)


def latest(root):
    return store.cases(root)[0]


def save(root, c, action, **kw):
    store.decide(
        root, c.key, c.version, decision(action, kw.pop("code", None)), confirmed=True, **kw
    )
    return latest(root)


def activate(root, c, limits=LIMITS):
    store.publish_rules(root, c.key, c.version, limits, confirmed=True)
    return latest(root)


def plate(root, users, line=CENTER):
    with access.bind(root, users["operator"]):
        annotated(root, annotation=line, production=ITEM, request_review=True)


def agree(root, case, verdict=VERDICTS[0], value=None):
    store.second_review(
        root,
        case.key,
        case.version,
        value or store.Observation("Scratch", "Major"),
        confirmed=True,
        location=verdict,
    )
    return latest(root)


def another(root, station):
    users, password = station
    access.provision(root, users["administrator"], "other-lead", "supervisor", password)
    return access.login(root, "other-lead", password)


@pytest.mark.parametrize(
    "changes",
    [
        dict(instruction="a"),
        dict(instruction="../QA"),
        dict(instruction="ABC\n"),
        dict(instruction="A" * 25),
        dict(marks=True),
        dict(marks=-1),
        dict(marks=6),
        dict(length_um=0),
        dict(length_um=True),
        dict(length_um=1.5),
        dict(length_um=1_000_000_001),
        dict(grade="Critical"),
        dict(grade=""),
    ],
)
def test_bad_limit(changes):
    with pytest.raises(ValueError):
        replace(LIMITS, **changes).validate()


def test_owner_can_preview_only(tmp_path):
    annotated(tmp_path, annotation=CENTER, production=ITEM)
    case = latest(tmp_path)
    assert flow.evaluate(case, LIMITS) == (flow.PENDING, flow.LOCATION)
    assert not flow.options(case, None)
    with pytest.raises(store.ManualError):
        activate(tmp_path, case)
    with pytest.raises(store.ManualError):
        save(tmp_path, case, flow.APPROVE)
    assert latest(tmp_path) == case


def test_decision_lifecycle_stale_rule_and_retention(tmp_path, station, monkeypatch):
    users, _ = station
    plate(tmp_path, users)
    with access.bind(tmp_path, users["supervisor"]):
        c = latest(tmp_path)
        with pytest.raises(store.ManualError):
            save(tmp_path, c, flow.APPROVE)
        with pytest.raises(store.ManualError):
            store.publish_rules(tmp_path, c.key, c.version, LIMITS, confirmed=False)
        pending = activate(tmp_path, c)
        assert pending.version != c.version
        assert flow.options(pending, access.actor()) == (flow.HOLD, flow.RETAKE)
        with pytest.raises(store.ManualError):
            save(tmp_path, pending, flow.APPROVE)
        held = save(tmp_path, pending, flow.HOLD)
        assert held.steps[-1].checks == (flow.PENDING, flow.LOCATION)
        with pytest.raises(store.ManualError):
            save(tmp_path, held, flow.HOLD)
        reviewed = agree(tmp_path, held)
        assert not flow.current(reviewed) and reviewed.steps == held.steps
        assert flow.evaluate(reviewed, LIMITS) == ()
        with pytest.raises(store.ManualError):
            store.decide(tmp_path, c.key, reviewed.version, decision(flow.APPROVE), confirmed=1)
        approved = save(tmp_path, reviewed, flow.APPROVE)
        assert flow.current(approved).actor == "shift-supervisor"
        assert flow.options(approved, access.actor()) == (flow.REOPEN,)
        for action in (flow.APPROVE, flow.REWORK, flow.HOLD):
            with pytest.raises(store.ManualError):
                save(tmp_path, approved, action)
        opened = save(tmp_path, approved, flow.REOPEN)
        done = save(tmp_path, opened, flow.REWORK)
        assert flow.current(done).decision.action == flow.REWORK
        with pytest.raises(store.ManualError):
            activate(tmp_path, done)
        old = store.surface_download(tmp_path, done.key, done.version, lambda c: b"obsolete")
        changed = activate(tmp_path, done, replace(LIMITS, instruction="QA-A2", marks=0))
        assert old() == b"" and flow.current(changed) is None
        assert changed.steps == done.steps and changed.rules[0].limits == LIMITS
        with pytest.raises(store.ManualError):
            save(tmp_path, done, flow.REOPEN)
        with pytest.raises(store.ManualError):
            activate(tmp_path, done, replace(LIMITS, instruction="QA-A3"))
        final = save(tmp_path, changed, flow.RETAKE)
        assert final.steps[-1].checks == (flow.COUNT,)
        monkeypatch.setattr(store, "_now", lambda: c.saved + store.PHOTO)
        expired = latest(tmp_path)
        assert expired.steps == final.steps and not expired.has_crop and not expired.findings
        assert not flow.options(expired, access.actor()) and not flow.current(expired)
        with pytest.raises(store.ManualError):
            save(tmp_path, expired, flow.HOLD)
        with pytest.raises(store.ManualError):
            activate(tmp_path, expired, replace(LIMITS, instruction="QA-A4"))
        monkeypatch.setattr(store, "_now", lambda: c.saved + store.ORDINARY)
        assert not store.cases(tmp_path)
    actions = [e[2:4] for e in access.activity(tmp_path, users["administrator"])]
    for label in ("manual.quality_rules", "manual.quality_decision"):
        assert (label, "ok") in actions and (label, "failed") in actions


def test_live_roles_strict_basis_and_no_self_review(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["supervisor"]):
        annotated(tmp_path, annotation=CENTER, production=ITEM, request_review=True)
        c = activate(tmp_path, latest(tmp_path))
        assert not flow.options(c, access.actor())
        with pytest.raises(store.ManualError):
            save(tmp_path, c, flow.HOLD)
    for role in ("reader", "operator", "administrator", "researcher"):
        with access.bind(tmp_path, users[role]):
            with pytest.raises(access.Denied):
                activate(tmp_path, c, replace(LIMITS, instruction="QA-B2"))
            with pytest.raises(access.Denied):
                save(tmp_path, c, flow.HOLD)
    with access.bind(tmp_path, another(tmp_path, station)):
        reviewed = agree(tmp_path, c)
        for d in (
            flow.Decision(flow.APPROVE, "raw text"),
            decision(flow.APPROVE, "DEV-123"),
            decision(flow.EXCEPTION, "DEV-123"),
            decision(flow.REOPEN),
            None,
        ):
            with pytest.raises(store.ManualError):
                store.decide(tmp_path, c.key, reviewed.version, d, confirmed=True)
        assert latest(tmp_path) == reviewed
        access.disable(tmp_path, users["administrator"], "other-lead")
        with pytest.raises(access.Denied):
            save(tmp_path, reviewed, flow.APPROVE)


def test_quality_decision_excludes_blind_reader_on_same_item(tmp_path, station):
    users, password = station
    plate(tmp_path, users)
    lead = another(tmp_path, station)
    reader = access.login(tmp_path, "other-lead", password, blind=True)
    with access.bind(tmp_path, users["supervisor"]):
        c = activate(tmp_path, agree(tmp_path, latest(tmp_path)), replace(LIMITS, marks=0))
    key = assign(tmp_path, users)
    with access.bind(tmp_path, reader):
        task = blind.offer(tmp_path)
        assert task is not None
    with access.bind(tmp_path, lead):
        save(tmp_path, c, flow.EXCEPTION, code="DEV-548", exception_confirmed=True)
    with access.bind(tmp_path, reader):
        assert blind.offer(tmp_path) is None
        with pytest.raises(visual.StorageError):
            save_blind(tmp_path, task)
    with access.bind(tmp_path, users["supervisor"]):
        assert blind.results(tmp_path)[key] == blind.Result(blind.PENDING, (), True)
    fresh, _ = participants(tmp_path, station)
    with access.bind(tmp_path, fresh):
        save_blind(tmp_path, blind.offer(tmp_path))


def test_numeric_exception_requires_independent_supervisor_and_backup(
    tmp_path, station, paths, monkeypatch
):
    users, _ = station
    plate(tmp_path, users)
    override = another(tmp_path, station)
    limits = replace(LIMITS, marks=0, length_um=100)
    with access.bind(tmp_path, users["supervisor"]):
        c = activate(tmp_path, agree(tmp_path, latest(tmp_path)), limits)
        assert flow.evaluate(c, limits) == (flow.COUNT, flow.LENGTH)
        with pytest.raises(store.ManualError):
            save(tmp_path, c, flow.EXCEPTION, code="D-12", exception_confirmed=True)
    with access.bind(tmp_path, override):
        for code, ok in (("D-12", False), (None, True), ("../../", True)):
            with pytest.raises(store.ManualError):
                save(tmp_path, c, flow.EXCEPTION, code=code, exception_confirmed=ok)
        with pytest.raises(store.ManualError):
            save(tmp_path, c, flow.APPROVE)
        case = save(tmp_path, c, flow.EXCEPTION, code="DEV-548", exception_confirmed=True)
        assert flow.current(case).actor == "other-lead"
        text = []
        draw = surface_report.Canvas.drawString

        def capture(pdf, x, y, s):
            text.append(s)
            return draw(pdf, x, y, s)

        monkeypatch.setattr(surface_report.Canvas, "drawString", capture)
        for greek in (True, False):
            render = partial(surface_report.render, greek=greek)
            assert store.surface_download(tmp_path, c.key, case.version, render)().startswith(
                b"%PDF"
            )
        assert "Έγκριση κατ’ εξαίρεση" in " ".join(text)
        for s in ("DEV-548", "other-lead", limits.instruction, ITEM.lot):
            assert s not in " ".join(text)
    path, dest, key = paths
    evidence = create(tmp_path, users, path, key)
    new = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, evidence.fingerprint, new, confirmed=True)
    admin = access.login(dest, "shift-admin", new)
    access.provision(dest, admin, "drill-reader", "reader", new)
    with access.bind(dest, access.login(dest, "drill-reader", new)):
        assert latest(dest) == case


def test_independent_hard_stops_legacy_upgrade_and_cascades(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["operator"]):
        add(
            tmp_path,
            product="MetalParts",
            surface=metal.Assessment(BASE, metal.NEGATIVE),
            observation=CLEAR,
            production=ITEM,
        )
        add(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        other, clear = store.cases(tmp_path)
        with pytest.raises(store.ManualError):
            activate(tmp_path, other)
        activate(tmp_path, clear)
        same, c = store.cases(tmp_path)
        assert same == other and c.version != clear.version
        assert flow.evaluate(c, LIMITS) == ()
        assert flow.evaluate(replace(c, production=None), LIMITS) == (flow.NO_LINK,)
        assert flow.evaluate(replace(c, repair=object()), LIMITS) == (flow.AFTER,)
        blocked = replace(c, surface=metal.Assessment(BASE, metal.UNABLE, (metal.LOW,)))
        assert flow.evaluate(blocked, LIMITS) == (flow.UNSUITABLE,)
        save(tmp_path, c, flow.APPROVE)
        done = store.cases(tmp_path)[1]
        assert flow.current(done).decision.action == flow.APPROVE
        store.remove(tmp_path, done.key, done.version, confirmed=True)
        assert store.cases(tmp_path) == (other,)
    with access.bind(tmp_path, users["operator"]):
        triple(tmp_path, request_review=True)
        fresh = latest(tmp_path)
        assert fresh.rules == c.rules and not fresh.steps
        assert {flow.OTHER, flow.UNGRADED, flow.PENDING, flow.COUNT} <= set(
            flow.evaluate(fresh, LIMITS)
        )


def test_measurement_boundary_and_unresolved_causes(tmp_path, station):
    users, _ = station
    plate(tmp_path, users)
    with access.bind(tmp_path, users["supervisor"]):
        c = activate(tmp_path, agree(tmp_path, latest(tmp_path)))

        def flags(line):
            return flow.evaluate(replace(c, annotation=replace(line, verdict=VERDICTS[0])), LIMITS)

        assert flags(LINE) == (flow.TRUNCATED, flow.UNGRADED, flow.UNSCALED)
        assert flags(replace(CENTER, scale=None)) == (flow.UNSCALED,)
        assert flags(replace(CENTER, grade=None)) == (flow.UNGRADED,)
        assert flags(replace(CENTER, grade=replace(CENTER.grade, level="Critical"))) == (
            flow.CONFLICT,
            flow.SEVERE,
        )
        assert flow.evaluate(replace(c, annotation=None), LIMITS) == (flow.UNMAPPED,)
        assert flow.evaluate(replace(c, second=CLEAR), LIMITS) == (flow.CONFLICT,)
        assert flow.evaluate(c, replace(LIMITS, length_um=9843)) == (flow.LENGTH,)
        assert flow.evaluate(c, replace(LIMITS, length_um=9844)) == ()
        reviewed = save(tmp_path, c, flow.APPROVE)
        store.investigate(
            tmp_path, c.key, reviewed.version, replace(SUSPECT, defect="Scratch"), acknowledged=True
        )
        changed = latest(tmp_path)
        assert flow.current(changed) is None and changed.steps == reviewed.steps
        assert flow.evaluate(changed, LIMITS) == (flow.CAUSE,)
        assert flow.options(changed, "other-lead") == (flow.HOLD, flow.RETAKE)


def test_disputed_position_and_fact_validation(tmp_path, station, paths):
    users, _ = station
    plate(tmp_path, users)
    with access.bind(tmp_path, users["supervisor"]):
        c = activate(
            tmp_path, agree(tmp_path, latest(tmp_path), VERDICTS[1]), replace(LIMITS, marks=0)
        )
        assert flow.evaluate(c, c.rules[-1].limits) == (flow.LOCATION, flow.COUNT)
        assert flow.EXCEPTION not in flow.options(c, "other-lead")
        save(tmp_path, c, flow.HOLD)
    with (
        vault.open_station(tmp_path) as (db, state),
        vault.payload(db, state, "manual", False) as (memory, _),
    ):
        memory.execute("UPDATE fv_quality_steps SET checks=0")
        memory.commit()
    with access.bind(tmp_path, users["supervisor"]), pytest.raises(store.ManualError):
        store.cases(tmp_path)
    path, _, key = paths
    with pytest.raises(backup.Unavailable):
        create(tmp_path, users, path, key)
    assert not path.exists()


def test_exact_mm_boundary():
    assert not flow.exceeds(3 * 0.1, 300)
    assert flow.exceeds(0.30000001, 300)
    assert not flow.exceeds(0.29999999, 300)


def test_compare_review_to_primary_grade_and_restore_rule_only(tmp_path, station, paths):
    users, _ = station
    plate(tmp_path, users)
    with access.bind(tmp_path, users["supervisor"]):
        c = activate(tmp_path, agree(tmp_path, latest(tmp_path)))
        assert c.status == "Reviewer confirms line grade"
        assert not flow.evaluate(c, LIMITS)
        for severity in ("Minor", "Critical", "Undetermined"):
            changed = replace(c, second=store.Observation("Scratch", severity))
            assert flow.CONFLICT in flow.evaluate(changed, LIMITS)
        store.remove(tmp_path, c.key, c.version, confirmed=True)
        assert not store.cases(tmp_path)
    path, dest, key = paths
    evidence = create(tmp_path, users, path, key)
    assert evidence.inventory.quality_rules == 1 and not evidence.inventory.quality_actions
    new = secrets.token_urlsafe(27)
    backup.restore(dest, path, key, evidence.fingerprint, new, confirmed=True)
    admin = access.login(dest, "shift-admin", new)
    access.provision(dest, admin, "drill-author", "operator", new)
    with access.bind(dest, access.login(dest, "drill-author", new)):
        annotated(dest, annotation=CENTER, production=ITEM, request_review=True)
        assert latest(dest).rules == c.rules and not latest(dest).steps
