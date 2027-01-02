"""Cross-check fictional populations and ensure filtering cannot confer clearance."""

from dataclasses import replace
from itertools import product

import pytest

from factoryvision.domain import analytics
from factoryvision.domain.analytics import Filters
from factoryvision.inference import dataset_allocation as allocation
from factoryvision.inference import dataset_analytics as service
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference.dataset_examples import SAMPLES


def test_reconcile_counts_without_adding_shared_plates():
    data = service.example().report()
    assert data["scope"] == "fictional_example" and data["allocation_sha256"] is None
    assert data["totals"] == {
        "views": 17,
        "plates": 11,
        "groups": 9,
        "sessions": 7,
        "lots": 5,
        "unresolved_groups": 2,
        "historical_groups": 1,
        "label_review_views": 1,
        "variant_views": 1,
    }
    assert data["plate_counts_by_source_sum"] == 13 and data["shared_plates"] == [7, 10]
    assert [(r["value"], r["plates"], r["views"]) for r in data["sources"]] == [
        (101, 6, 8),
        (102, 7, 9),
    ]
    assert {r["value"]: r["views"] for r in data["categories"]} == {
        "scratch": 9,
        "other_defect": 4,
        "impurity": 3,
        "unknown": 1,
    }
    assert not data["partial_groups"] and not data["independence_established"]
    assert not any(v for k, v in data.items() if k.endswith("_allowed"))
    assert [row["code"] for row in data["rows"]] == [f"V{i:02}" for i in range(1, 18)]
    assert all(not isinstance(v, bytes) for r in data["rows"] for v in r.values())


def test_filtered_out_ancestor_keeps_the_whole_group_restricted():
    ledger = service.example()
    data = ledger.report(
        Filters(
            source=101,
            focus="variants",
            role=allocation.HOLD,
            session="S07",
            lot="L05",
            category="scratch",
        )
    )
    assert data["totals"]["variant_views"] == data["totals"]["historical_groups"] == 1
    assert data["partial_groups"] == ["V15"] and not data["shared_plates"]
    assert [r["code"] for r in data["rows"]] == ["V16"]
    row = data["rows"][0]
    assert row["derived_from"] == "V15" and row["issue"] == "historical"
    assert ledger.report(Filters(focus="originals"))["totals"]["views"] == 16
    subset = ledger.report(Filters(source=102, focus="unresolved"))
    assert [r["code"] for r in subset["rows"]] == ["V14", "V17"]
    assert subset["partial_groups"] == ["V13"]
    assert subset["totals"]["unresolved_groups"] == 2
    assert subset["totals"]["label_review_views"] == 1
    assert all(row["role"] == allocation.HOLD for row in subset["rows"])


def test_empty_selection_and_repeated_filtering_do_not_reuse_prior_counts():
    ledger = service.example()
    first = ledger.report(Filters(source=101))
    empty = ledger.report(Filters(source=102, role=ds.CAL))
    assert not any(empty["totals"].values())
    assert all(
        not empty[k]
        for k in ("rows", "categories", "roles", "sources", "shared_plates", "partial_groups")
    )
    assert first == ledger.report(Filters(source=101))
    assert ledger.report()["totals"]["plates"] == 11


def test_all_lockable_layouts_reconcile_each_role_and_keep_digest():
    accepted = set()
    for values in product(ds.SPLITS, repeat=5):
        plan = dict(zip(allocation.example(), values, strict=True))
        if not allocation.report(plan)["can_lock"]:
            continue
        token = allocation.lock(plan)
        accepted.add(token.digest)
        receipt = allocation.locked(token)["plan"]
        ledger = service.locked(token)
        assert ledger.report()["allocation_sha256"] == token.digest
        assert ledger.report()["scope"] == "locked_exercise"
        for role, expected in receipt["counts"].items():
            data = ledger.report(Filters(role=role))
            assert not data["partial_groups"]
            assert all(data["totals"][k] == v for k, v in expected.items())
            assert {r["code"] for r in data["rows"]} == {
                k for k, v in receipt["layout"].items() if v == role
            }
    assert len(accepted) == 20
    with pytest.raises(ValueError):
        service.locked(replace(allocation.lock(allocation.example()), digest="old"))


def test_import_never_guesses_session_lot_variants_or_roles():
    data = service.imported(SAMPLES[:6]).report()
    assert data["scope"] == "unassigned_practice_views"
    assert data["context_revision"] is data["allocation_sha256"] is None
    assert data["totals"]["views"] == 6 and data["totals"]["plates"] == 4
    assert data["totals"]["unresolved_groups"] == 4 and data["totals"]["label_review_views"] == 2
    assert [r["value"] for r in data["roles"]] == ["Unassigned"]
    for row in [data["totals"], *data["sources"], *data["roles"]]:
        assert row["sessions"] is row["lots"] is row["variant_views"] is None
        assert row["historical_groups"] is None
    assert not any(r["variant"] is not None for r in data["rows"])
    partial = service.imported(SAMPLES[:6]).report(Filters(focus="label_review"))
    assert [r["code"] for r in partial["rows"]] == ["FV-03", "FV-06"]
    with pytest.raises(ValueError):
        service.imported(SAMPLES[:1] * 2)
    with pytest.raises(ValueError):
        service.imported(SAMPLES).report(Filters(focus="variants"))


@pytest.mark.parametrize(
    "bad",
    [
        {},
        Filters(source=True),
        Filters(source=101.0),
        Filters(source=103),
        Filters(role="Testing"),
        Filters(session="S00"),
        Filters(lot=""),
        Filters(category="hidden"),
        Filters(focus="hold"),
    ],
)
def test_unrecognized_filters_fail_closed(bad):
    with pytest.raises(ValueError):
        service.example().report(bad)


def test_ledger_and_context_must_still_match(monkeypatch):
    rows = service.example().rows
    for invalid in ((), rows + rows[:1], (*rows[:-1], replace(rows[-1], session=None))):
        with pytest.raises(ValueError):
            analytics.summarize(invalid, Filters())
    source, plate, session, lot, code, text = service._LOG["V02"]
    for altered in (
        (source, 2, session, lot, code, text),
        (source, plate, session, "L02", code, text),
        (source, plate, "S05", lot, code, text),
        (source, plate, session, lot, code, "Other"),
    ):
        monkeypatch.setitem(service._LOG, "V02", altered)
        with pytest.raises(ValueError):
            service.example()
    monkeypatch.delitem(service._LOG, "V02")
    with pytest.raises(ValueError):
        service.example()
