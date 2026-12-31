"""Exercise the same manual store, role gate and exact finding navigation as V1.7."""

from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_metal_surface import field
from test_review_app import button
from test_root_cause_ui import contains, html, reports
from test_surface_analytics import CENTER, triple
from test_surface_analytics_ui import REFRESH, aligned, choice, start
from test_surface_annotation import annotated
from test_traceability import ITEM

from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store
from factoryvision.inference import surface_analytics as stats


def fill(root, sequence, lot="First", *, review=False):
    for i, indicator in enumerate(sequence):
        code = replace(ITEM, lot=lot, serial=str(i))
        if indicator == "+":
            triple(root, code, request_review=review)
        else:
            annotated(root, production=code, annotation=CENTER, request_review=review)


def select(at, name, part):
    control = field(at.selectbox, name)
    (label,) = [v for v in control.options if part in v]
    choice(at, name, label)


@pytest.mark.parametrize("stale", [False, True])
def test_increase_bilingual_previous_source_and_stale(source_app, stale):
    at, engine = source_app
    fill(engine.root, "+----+++--")
    first = store.cases(engine.root)[-1]
    start(at)
    assert not contains(at.warning, "Lot warnings")
    aligned(at).check().run()
    assert contains(at.warning, "Lot warnings · 2.")
    assert "Evidence for this warning" in html(at)
    assert "E1 · Dent · First · 3/5 · Increase" in field(at.selectbox, "Warning to inspect").options
    assert contains(at.text, first.key[:12])
    assert len(field(at.selectbox, "Warning finding").options) == 3
    field(at.radio, "Evidence group").set_value("Previous five").run()
    options = field(at.selectbox, "Warning finding").options
    assert len(options) == 1 and "UTC" in options[0] and first.key[:12] in options[0]
    assert options[0].startswith(f"{first.key[:12]} · Finding 3")
    switch(at, "el")
    assert "Στοιχεία προειδοποίησης" in html(at)
    assert contains(at.text, "E1 · Βαθούλωμα · First · 3/5 · Αύξηση")
    assert first.key[:12] in field(at.selectbox, "Εύρημα προειδοποίησης").options[0]
    switch(at, "en")
    if stale:
        store.remove(engine.root, first.key, first.version, confirmed=True)
    button(at, "Open warning finding").click().run()
    assert not at.exception and at.radio("fv_reports_area").value == "Daily work"
    if stale:
        assert contains(at.warning, "finding changed or expired")
    else:
        assert at.selectbox("manual_selection").value == first.key
        assert field(at.selectbox, "Focus finding").value == 2


def test_lots_with_pending_locations_filter_and_realign(source_app):
    at, engine = source_app
    for lot in ("Minor", "Scratch"):
        fill(engine.root, "+-+--", lot)
    start(at)
    aligned(at).check().run()
    assert contains(at.warning, "Lot warnings · 4.")
    choice(at, "Finding type", "Dent")
    assert contains(at.warning, "Lot warnings · 2.")
    select(at, "Warning to inspect", " · Scratch · ")
    assert contains(at.text, "Also found in lots · Minor")
    assert "Across lots" in field(at.selectbox, "Warning to inspect").options[0]
    assert contains(at.caption, "No complete")
    assert len(field(at.selectbox, "Warning finding").options) == 2
    field(at.checkbox, "Only locations matched by a supervisor").check().run()
    assert contains(at.caption, "No warning rule met")
    assert "Evidence for this warning" not in html(at)
    field(at.checkbox, "Only locations matched by a supervisor").uncheck().run()
    assert contains(at.warning, "Lot warnings")
    triple(engine.root, replace(ITEM, lot="Minor", serial="another"))
    button(at, REFRESH).click().run()
    assert not aligned(at).value and "Evidence for this warning" not in html(at)
    field(at.radio, "Lot selection").set_value("One lot").run()
    aligned(at).check().run()
    assert not contains(at.text, "Also found in lots")
    at.toggle("fv_surface_stats_open").set_value(False).run()
    assert not contains(at.warning, "Lot warnings")


def test_missing_codes_and_ambiguous_time(source_app, monkeypatch):
    at, engine = source_app
    for _ in range(5):
        triple(engine.root, None)
    start(at)
    aligned(at).check().run()
    assert contains(at.caption, "Early warnings need production codes")
    assert not contains(at.warning, "Lot warnings")
    timestamp = store._now()
    monkeypatch.setattr(store, "_now", lambda: timestamp)
    fill(engine.root, "+++++++")
    triple(engine.root, replace(ITEM, lot="First", serial="0"))
    button(at, REFRESH).click().run()
    control = field(at.selectbox, "Surface setup")
    control.select_index(next(i for i, v in enumerate(control.options) if "Line" in v)).run()
    aligned(at).check().run()
    assert contains(at.caption, "first save times are tied · 1")
    assert contains(at.info, "Insufficient evidence")
    assert contains(at.info, "Equal save times")
    assert not contains(at.warning, "Lot warnings")


def test_supervisor_only_does_not_infer_increase_from_review_frequency(source_app, monkeypatch):
    at, engine = source_app
    fill(engine.root, "++++++++++")
    source = stats.read(engine.root)
    (scope,) = source.groups
    rows = source.groups[scope]
    adjusted = tuple(
        replace(
            r, marks=tuple(replace(m, verdict=stats.MATCH if i >= 7 else None) for m in r.marks)
        )
        for i, r in enumerate(rows)
    )
    monkeypatch.setattr(stats, "read", lambda _: replace(source, groups={scope: adjusted}))
    start(at)
    aligned(at).check().run()
    field(at.checkbox, "Only locations matched by a supervisor").check().run()
    assert contains(at.info, "Increase withheld")
    assert "Pending only · excluded" in html(at)
    assert "Evidence group" not in [w.label for w in at.radio]
    assert contains(at.text, "Concentration")
    assert not contains(at.text, "Increase")


def test_protected_warning_handover(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        fill(engine.root, "+++++", "SECRET-LOT", review=True)
    sign_in(at.run(), "supervisor", password)
    start(at)
    aligned(at).check().run()
    assert contains(at.warning, "Lot warnings")
    assert contains(at.text, "SECRET-LOT")
    button(at, "Sign out of station").click().run()
    assert "SECRET-LOT" not in repr(at.session_state.to_dict())
    sign_in(at, "operator", password)
    reports(at)
    assert "Evidence for this warning" not in html(at)
    assert not contains(at.warning, "Lot warnings")
