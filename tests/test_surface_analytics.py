"""Spatial aggregation uses retained observations only, never raw image data."""

from dataclasses import replace
from datetime import date

import pytest
from test_inspection_access import station as station
from test_manual_inspection import add
from test_metal_surface import BASE, CLEAR
from test_surface_annotation import SURFACE, annotated
from test_surface_map import BOX, DENT, MINOR, mapped
from test_surface_measurement import GRADE, SCALE
from test_traceability import ITEM

from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store
from factoryvision.inference import metal_surface as metal
from factoryvision.inference import surface_analytics as stats
from factoryvision.inference import surface_map as maps
from factoryvision.inference.surface_annotation import VERDICTS, Annotation

CENTER = Annotation(((100, 85), (156, 85)), scale=SCALE, grade=GRADE)
NEAR = maps.Finding("Scratch", BOX, Annotation(((111, 82), (140, 82)), scale=SCALE, grade=MINOR))
SCOPE = stats.Scope(BASE, ITEM.product, ITEM.line, ITEM.station, ITEM.view)
DAY = 86_400_000_000


def triple(root, production=ITEM, **kwargs):
    mapped(root, annotation=CENTER, additional=(NEAR, DENT), production=production, **kwargs)


def result(root, scope=SCOPE, filters=stats.ALL, lots=()):
    sample = stats.read(root)
    token, _ = stats.selection(sample, scope, lots)
    return stats.analyze(sample, scope, filters, lots, aligned_selection=token)[0]


def test_empty_general_and_no_pixels(tmp_path, monkeypatch):
    assert stats.read(tmp_path) == stats.Sample(0, 0, {})
    assert not list(tmp_path.iterdir())
    add(tmp_path)
    assert not stats.read(tmp_path).groups
    triple(tmp_path)
    for name in ("load_after", "load_map", "load_crop", "_pixels"):
        monkeypatch.setattr(store, name, lambda *a: pytest.fail("image requested"))
    summary = result(tmp_path)
    assert (summary.mapped, summary.matching, summary.unreviewed) == (1, 1, 3)
    assert len(summary.matches) == 3 and sum(summary.counts) == 2
    assert summary.counts[12] == 1 and not summary.repeated
    assert [m.cell for _, m in summary.matches] == ["C3", "C3", "E1"]
    assert summary.breakdown("defect") == [("Scratch", 2), ("Dent", 1)]
    assert dict(summary.breakdown("level")) == {"Major": 1, "Minor": 1, "Undetermined": 1}
    assert ITEM.serial not in repr(summary)
    assert "points=" not in repr(summary)


def test_lots_unique_identity_and_fixed_denominators(tmp_path):
    triple(tmp_path)
    triple(tmp_path, replace(ITEM, shift="PM", method="QR"))
    annotated(tmp_path, production=replace(ITEM, serial="OTHER"), annotation=CENTER)
    triple(tmp_path, replace(ITEM, lot="B"))
    triple(tmp_path, None)
    triple(tmp_path, None)
    sample = stats.read(tmp_path)
    assert len(sample.groups) == 2 and sample.retained == 6
    left, right = stats.analyze(
        sample,
        SCOPE,
        lots=(ITEM.lot, "B"),
        aligned_selection=stats.selection(sample, SCOPE, (ITEM.lot, "B"))[0],
    )
    assert left.mapped == left.matching == 2 and left.repeats == 1
    assert left.counts[12] == 2 and left.repeated == ("C3",)
    assert right.mapped == 1 and not right.repeated
    selected = result(tmp_path, filters=stats.Filters("Dent", "Undetermined"), lots=(ITEM.lot,))
    assert selected.mapped == 2 and selected.matching == 1 and len(selected.matches) == 1
    assert not result(tmp_path, filters=stats.Filters("Dent", "Major")).matches
    assert result(tmp_path, filters=stats.Filters(level="Minor")).matching == 2
    unlinked = result(tmp_path, stats.Scope(BASE))
    assert unlinked.mapped == 2 and not unlinked.repeats
    assert sum(unlinked.counts) == 4
    with pytest.raises(ValueError):
        stats.analyze(sample, stats.Scope(BASE), lots=("B",))


@pytest.mark.parametrize(
    "change", [dict(product="OTHER"), dict(line="OTHER"), dict(station="OTHER"), dict(view="BACK")]
)
def test_separate_production_context(tmp_path, change):
    triple(tmp_path)
    triple(tmp_path, replace(ITEM, **change))
    assert len(stats.read(tmp_path).groups) == 2 and result(tmp_path).mapped == 1


@pytest.mark.parametrize(
    "change",
    [dict(source="Camera"), dict(angle=45), dict(roi=(2, 0, 100, 100)), dict(max_light=255.0)],
)
def test_separate_settings(tmp_path, change):
    triple(tmp_path)
    setup = replace(BASE, **change)
    triple(tmp_path, surface=replace(SURFACE, setup=setup), source=setup.source)
    assert len(stats.read(tmp_path).groups) == 2 and result(tmp_path).mapped == 1


def test_exclude_unresolved_and_avoid_replacing_earliest(tmp_path, monkeypatch):
    start = store._now()
    monkeypatch.setattr(store, "_now", lambda: start)
    annotated(tmp_path, surface=replace(SURFACE, outcome=metal.UNABLE), production=ITEM)
    annotated(
        tmp_path,
        surface=replace(SURFACE, outcome=metal.NEGATIVE),
        annotation=None,
        observation=CLEAR,
        production=replace(ITEM, serial="B"),
    )
    monkeypatch.setattr(store, "_now", lambda: start + 1)
    triple(tmp_path)
    triple(tmp_path, replace(ITEM, serial="B"))
    res = result(tmp_path)
    assert (res.unresolved, res.unmarked, res.repeats, res.mapped) == (1, 1, 2, 0)
    assert not res.matches and not res.weeks
    monkeypatch.setattr(store, "_now", lambda: start + store.PHOTO)
    sample = stats.read(tmp_path)
    assert sample.expired == 2 and result(tmp_path).mapped == 0 and result(tmp_path).repeats == 2
    monkeypatch.setattr(store, "_now", lambda: start + store.PHOTO + 1)
    sample = stats.read(tmp_path)
    assert not sample.groups and sample.expired == 4
    monkeypatch.setattr(store, "_now", lambda: start + store.ORDINARY + 1)
    assert stats.read(tmp_path).retained == 0


def test_week_boundaries_utc_and_no_false_zero_weeks(tmp_path, monkeypatch):
    monday = 1_767_571_200_000_000  # 2026-01-05 UTC
    for i, stamp in enumerate((monday - 1, monday, monday + 1, monday + DAY * 14)):
        monkeypatch.setattr(store, "_now", lambda stamp=stamp: stamp)
        annotated(
            tmp_path,
            annotation=CENTER if i == 0 else NEAR.line,
            production=replace(ITEM, serial=str(i)),
        )
    summary = result(tmp_path, filters=stats.Filters(level="Major"))
    assert summary.weeks == (
        stats.Period(date(2025, 12, 29), 1, 1, 1),
        stats.Period(date(2026, 1, 5), 2, 0, 0),
        stats.Period(date(2026, 1, 19), 1, 0, 0),
    )


def test_location_verdict_and_role_gates(tmp_path, station):
    users, _ = station
    with access.bind(tmp_path, users["operator"]):
        triple(tmp_path, request_review=True)
        (case,) = store.cases(tmp_path)
    for name in ("operator", "administrator", "reader", "researcher"):
        with access.bind(tmp_path, users[name]), pytest.raises(access.Denied):
            stats.read(tmp_path)
    with pytest.raises(access.Denied):
        stats.read(tmp_path)
    with access.bind(tmp_path, users["supervisor"]):
        assert not result(tmp_path, filters=stats.Filters(matches_only=True)).matches
        store.second_review(
            tmp_path,
            case.key,
            case.version,
            store.Observation("Dent", "Critical"),
            confirmed=True,
            location=VERDICTS,
        )
        current = result(tmp_path)
        assert current.disputed == 2 and current.unreviewed == 0 and current.mapped == 1
        assert current == result(tmp_path, filters=stats.Filters(matches_only=True))
        assert current.breakdown("level") == [("Major", 1)]
        assert current.breakdown("defect") == [("Scratch", 1)]


@pytest.mark.parametrize(
    "bad", [dict(defect="Missing"), dict(level="Severe"), dict(matches_only=1)]
)
def test_invalid_filters(bad):
    with pytest.raises(ValueError):
        stats.Filters(**bad)


@pytest.mark.parametrize("lots", [["X"], ("X",), ("X", "Y", "Z"), (ITEM.lot, ITEM.lot), (None,)])
def test_invalid_lot_selection(tmp_path, lots):
    triple(tmp_path)
    with pytest.raises(ValueError):
        result(tmp_path, lots=lots)


def test_case_version_deletion_and_setup_scope(tmp_path):
    triple(tmp_path)
    (case,) = store.cases(tmp_path)
    store.remove(tmp_path, case.key, case.version, confirmed=True)
    with pytest.raises(ValueError):
        result(tmp_path)


@pytest.mark.parametrize(
    "points,cell",
    [
        (((0, 0), (1, 0)), "A1"),
        (((255, 170), (254, 170)), "E5"),
        (((0, 0), (0, 170), (255, 170)), "A5"),
        (((255, 170), (0, 170), (0, 0)), "A5"),
    ],
)
def test_half_arclength_inside_roi_not_crop_or_endpoints(tmp_path, points, cell):
    scope = replace(BASE, roi=(24, 24, 76, 76))
    annotated(tmp_path, annotation=Annotation(points), surface=replace(SURFACE, setup=scope))
    item = result(tmp_path, stats.Scope(scope))
    assert item.matches[0][1].cell == cell


@pytest.mark.parametrize("linked", [True, False])
def test_overlay_needs_current_scope_confirmation(tmp_path, linked):
    scope = SCOPE if linked else stats.Scope(BASE)
    for i in range(2):
        triple(tmp_path, replace(ITEM, serial=str(i)) if linked else None)
    sample = stats.read(tmp_path)
    token, _ = stats.selection(sample, scope)
    (unverified,) = stats.analyze(sample, scope)
    assert unverified.matching == 2 and not unverified.counts and not unverified.repeated
    (confirmed,) = stats.analyze(sample, scope, aligned_selection=token)
    assert confirmed.counts[12] == 2
    triple(tmp_path, replace(ITEM, serial="third") if linked else None)
    (changed,) = stats.analyze(stats.read(tmp_path), scope, aligned_selection=token)
    assert not changed.counts
