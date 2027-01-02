"""An exercise may fix a proposal but can never confer independence or data rights."""

import json
from dataclasses import replace
from itertools import product

import pytest

from factoryvision.domain import allocation
from factoryvision.inference import dataset_allocation as service
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference.dataset_examples import SAMPLES


def test_transitive_roles_reasons_and_exact_counts():
    draft = service.report(service.draft())
    assert draft["conflicts"] == ["V01", "V09"]
    assert not draft["can_lock"] and not draft["missing_roles"]
    data = service.report(service.example())
    assert data["can_lock"] and not data["conflicts"]
    assert data["counts"] == {
        ds.DEV: dict(groups=2, plates=3, views=5),
        ds.CAL: dict(groups=2, plates=2, views=3),
        ds.EVAL: dict(groups=2, plates=2, views=4),
        service.HOLD: dict(groups=3, plates=4, views=5),
    }
    groups = {r["id"]: r for r in data["groups"]}
    assert groups["V01"]["views"] == ["V01", "V02", "V03", "V04"]
    assert groups["V01"]["choices"] == [ds.DEV]
    assert groups["V05"]["choices"] == [ds.CAL] and not groups["V05"]["editable"]
    assert groups["V07"]["choices"] == groups["V11"]["choices"] == list(ds.SPLITS)
    assert groups["V09"]["choices"] == groups["V10"]["choices"] == [ds.DEV, ds.CAL]
    assert groups["V09"]["reasons"] == ["single"]
    assert groups["V10"]["reasons"] == ["independence"]
    assert groups["V13"]["reasons"] == ["unknown"]
    assert groups["V15"]["reasons"] == ["historical"]
    assert groups["V17"]["reasons"] == ["unresolved"]
    assert all(not groups[k]["choices"] for k in ("V13", "V15", "V17"))
    assert {link["reason"] for link in data["links"]} == {"derivative", "plate", "capture"}
    assert not any(v for k, v in data.items() if k.endswith("_allowed"))
    assert not data["independence_established"]


def test_all_243_plans_require_each_role_and_independent_reviews():
    locked = set()
    for roles in product(ds.SPLITS, repeat=5):
        a, b, c, d, e = roles
        plan = dict(zip(("V01", "V07", "V09", "V10", "V11"), roles, strict=True))
        expected = a == ds.DEV and ds.EVAL not in (c, d) and ds.EVAL in (b, e)
        data = service.report(plan)
        assert data["can_lock"] is expected
        if not expected:
            with pytest.raises(ValueError):
                service.lock(plan)
            continue
        token = service.lock(plan)
        assert service.lock(dict(reversed(plan.items()))) == token
        receipt = service.locked(token)
        assert receipt["status"] == "practice_locked"
        assert receipt["plan_sha256"] == token.digest
        assert json.loads(json.dumps(receipt))["plan"] == data
        layout = data["layout"]
        assert len(layout) == 17
        assert {layout[f"V{i:02}"] for i in range(1, 5)} == {ds.DEV}
        assert layout["V05"] == layout["V06"] == ds.CAL
        assert layout["V07"] == layout["V08"] == b
        assert layout["V11"] == layout["V12"] == e
        assert {layout[f"V{i:02}"] for i in range(13, 18)} == {service.HOLD}
        locked.add(token.digest)
    assert len(locked) == 20


def test_one_missing_role_prevents_lock_without_group_conflicts():
    data = service.report({**service.example(), "V07": ds.CAL, "V11": ds.DEV})
    assert data["missing_roles"] == [ds.EVAL]
    assert not data["can_lock"] and not data["conflicts"]


def test_untrusted_partial_and_forced_assignments_rejected():
    example = service.example()
    for bad in (
        None,
        {},
        list(example),
        {**example, "V01": None},
        {**example, "V07": service.HOLD},
        {**example, "V02": ds.DEV},
        {**example, "V05": ds.CAL},
        {**example, "V13": ds.DEV},
        {**example, "V15": ds.EVAL},
    ):
        with pytest.raises(ValueError):
            service.lock(bad)


def test_locked_snapshot_binds_all_evidence_and_cannot_persist_edits(monkeypatch):
    draft = service.example()
    original = service.lock(draft)
    before = service.locked(original)
    before["plan"]["layout"]["V01"] = ds.EVAL
    draft["V10"] = ds.CAL
    other = service.lock(draft)
    assert service.locked(original)["plan"]["layout"]["V01"] == ds.DEV
    for bad in (
        None,
        replace(original, digest=other.digest),
        replace(original, assignments=other.assignments),
        replace(original, assignments=original.assignments + original.assignments),
    ):
        with pytest.raises(ValueError):
            service.locked(bad)
    views = service._VIEWS
    monkeypatch.setattr(service, "_VIEWS", (*views[:-1], replace(views[-1], source=101)))
    with pytest.raises(ValueError, match="changed"):
        service.locked(original)


def test_held_ancestor_blocks_descendants_before_review_filters():
    original = allocation.View("x", 101, 1, 1, ds.TEST, ds.ONE)
    copy = allocation.View("y", 102, 2, 2, ds.NEW, ds.TWO, True, derived_from="x")
    more = replace(copy, code="z", plate=3, derived_from=None, exposure=ds.UNKNOWN)
    groups, _, rows = service._groups((original, copy, more))
    assert groups == (("x", "y", "z"),)
    assert rows[0]["reasons"] == ["historical", "unknown"]
    assert not rows[0]["choices"] and not rows[0]["editable"]
    for bad in (
        (copy,),
        (original, original),
        (replace(original, plate=0),),
        (replace(original, exposure="unseen"),),
        (replace(original, method="other"),),
        (replace(original, reserved="other"),),
        (replace(original, exposure=ds.USED, reserved=ds.CAL),),
    ):
        with pytest.raises(ValueError):
            service._groups(bad)
    with pytest.raises(ValueError):
        allocation.expand(groups, {"z": ds.CAL}, service.ROLES)


def test_confirmed_import_has_neither_destinations_nor_lock():
    data = service.imported(SAMPLES[:6])
    assert not data["can_lock"] and "layout" not in data
    assert data["selected_views"] == 6 and len(data["groups"]) == 4
    assert data["groups"][0]["views"] == ["FV-01", "FV-02"]
    for group in data["groups"]:
        assert not group["choices"] and not group["editable"]
        assert group["reasons"] == ["unknown", "missing_capture", "unresolved"]
    with pytest.raises(ValueError):
        service.lock(data)
    for samples in ((), list(SAMPLES), (SAMPLES[0],) * 2, (replace(SAMPLES[0], parent=17),)):
        with pytest.raises(ValueError):
            service.imported(samples)
