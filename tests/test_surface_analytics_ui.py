"""Statistics navigation, mobile-safe summaries, language and live revalidation."""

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
from test_surface_annotation import annotated
from test_traceability import ITEM

from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as store

OPEN = "fv_surface_stats_open"
REFRESH = "Refresh surface analytics"


def start(at):
    reports(at)
    at.radio("fv_reports_area").set_value("Statistics").run()
    at.toggle(OPEN).set_value(True).run()
    assert not at.exception


def aligned(at):
    return next(w for w in at.checkbox if "I verified the same part" in w.label)


def choice(at, name, label):
    control = field(at.selectbox, name)
    control.set_value(control.options.index(label)).run()
    assert not at.exception


def test_empty_disabled_unavailable_and_closed(source_app, monkeypatch):
    at, engine = source_app
    start(at)
    assert contains(at.info, "No recent plate")
    triple(engine.root)
    button(at, REFRESH).click().run()
    assert 'class="fv-metal-grid"' in html(at)

    def failed(*a, **kw):
        raise store.ManualError("untrusted detail")

    monkeypatch.setattr(store, "cases", failed)
    button(at, REFRESH).click().run()
    assert contains(at.warning, "Surface analytics unavailable")
    assert not contains(at.warning, "untrusted")
    assert 'class="fv-metal-grid"' not in html(at)
    at.toggle(OPEN).set_value(False).run()
    assert not contains(at.warning, "Surface analytics unavailable")


def test_two_lots_filters_and_bilingual_refresh(source_app):
    at, engine = source_app
    triple(engine.root, replace(ITEM, lot="Minor"))
    triple(engine.root, replace(ITEM, lot="Minor", serial="another"))
    annotated(engine.root, annotation=CENTER, production=replace(ITEM, lot="Scratch"))
    start(at)
    assert 'class="fv-metal-grid"' not in html(at)
    assert "Weekly trend" in html(at)
    aligned(at).check().run()
    assert html(at).count('class="fv-metal-grid"') == 1
    field(at.radio, "Lot selection").set_value("Two lots").run()
    assert not aligned(at).value and 'class="fv-metal-grid"' not in html(at)
    assert field(at.selectbox, "Compare with lot").options == ["Scratch"]
    aligned(at).check().run()
    assert html(at).count('class="fv-metal-grid"') == 2
    assert contains(at.markdown, "C3 (2)")
    choice(at, "Finding type", "Dent")
    assert contains(at.info, "No findings match") and "2/2" in html(at)
    assert "1/1" not in html(at)
    switch(at, "el")
    assert field(at.selectbox, "Παρτίδα αναφοράς").options == ["Minor", "Scratch"]
    assert field(at.selectbox, "Σύγκριση με παρτίδα").options == ["Scratch"]
    assert "Χάρτης συχνότητας ανά ζώνη" in html(at)
    assert "Εβδομαδιαία εξέλιξη" in html(at)
    assert contains(at.text, "Παρτίδα παραγωγής · Minor")
    switch(at, "en")
    choice(at, "Provisional severity", "Major")
    assert "Open source finding" not in {b.label for b in at.button}
    choice(at, "Provisional severity", "Undetermined")
    field(at.checkbox, "Only locations matched by a supervisor").check().run()
    assert "Open source finding" not in {b.label for b in at.button}
    field(at.radio, "Lot selection").set_value("One lot").run()
    assert not aligned(at).value
    aligned(at).check().run()
    assert html(at).count('class="fv-metal-grid"') == 1
    triple(engine.root, replace(ITEM, lot="Minor", serial="last"))
    button(at, REFRESH).click().run()
    assert not aligned(at).value and 'class="fv-metal-grid"' not in html(at)
    assert field(at.checkbox, "Only locations matched by a supervisor").value
    assert field(at.selectbox, "Finding type").value == 3
    assert field(at.selectbox, "Provisional severity").value == 4
    triple(engine.root, replace(ITEM, lot="A"))
    button(at, REFRESH).click().run()
    assert field(at.radio, "Lot selection").value == "One lot"
    assert contains(at.text, "Production lot · Minor")
    for row in store.cases(engine.root):
        if row.production.trace.lot == "Minor":
            store.remove(engine.root, row.key, row.version, confirmed=True)
    button(at, REFRESH).click().run()
    assert contains(at.warning, "previous selection is unavailable")
    assert "Weekly trend" not in html(at)
    field(at.selectbox, "Surface lot").select_index(1).run()
    assert contains(at.text, "Production lot · Scratch")


def test_disjoint_calendar_weeks_and_zero_are_distinct(source_app, monkeypatch):
    at, engine = source_app
    monday = 1_767_571_200_000_000
    monkeypatch.setattr(store, "_now", lambda: monday - 1)
    triple(engine.root)
    monkeypatch.setattr(store, "_now", lambda: monday)
    triple(engine.root, replace(ITEM, lot="Z"))
    start(at)
    field(at.radio, "Lot selection").set_value("Two lots").run()
    choice(at, "Provisional severity", "Critical")
    timeline = html(at).split("<caption>Weekly trend</caption>")[1].split("</table>")[0]
    assert timeline.count("No data") == timeline.count("0/1") == 2
    assert "2025-12-29</th><td><strong>0/1" in timeline
    assert "2026-01-05</th><td>No data</td>" in timeline
    switch(at, "el")
    assert "Χωρίς δεδομένα" in html(at)


def test_unlinked_overlay_clears_on_navigation_and_setup_change(source_app):
    at, engine = source_app
    triple(engine.root, None)
    triple(engine.root, None)
    triple(engine.root)
    start(at)
    assert contains(at.info, "Missing production codes")
    assert "Lot selection" not in {w.label for w in at.radio}
    aligned(at).check().run()
    assert "Mapped inspections" in html(at) and "Mapped items" not in html(at)
    at.radio("fv_reports_area").set_value("Daily work").run()
    assert 'class="fv-metal-grid"' not in html(at)
    at.radio("fv_reports_area").set_value("Statistics").run()
    assert not at.toggle(OPEN).value
    at.toggle(OPEN).set_value(True).run()
    assert not aligned(at).value
    field(at.selectbox, "Surface setup").select_index(1).run()
    assert "Mapped items" in html(at)


@pytest.mark.parametrize("stale", [False, True])
def test_zone_to_exact_secondary_finding_or_stale(source_app, stale):
    at, engine = source_app
    triple(engine.root)
    (case,) = store.cases(engine.root)
    start(at)
    choice(at, "Inspect a zone", "E1")
    assert contains(at.caption, "Zone E1 · X 80–100% · Y 0–20%")
    assert "Finding 3" in field(at.selectbox, "Source finding").options[0]
    if stale:
        store.remove(engine.root, case.key, case.version, confirmed=True)
    button(at, "Open source finding").click().run()
    assert not at.exception and at.radio("fv_reports_area").value == "Daily work"
    if stale:
        assert contains(at.warning, "finding changed or expired")
        assert "Focus finding" not in {w.label for w in at.selectbox}
    else:
        assert at.selectbox("manual_selection").value == case.key
        assert field(at.selectbox, "Focus finding").value == 2
        assert contains(at.caption, "Opened from surface analytics · Finding 3")


def test_statistics_permissions_and_handover(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        triple(engine.root, request_review=True)
        (case,) = store.cases(engine.root)
    sign_in(at.run(), "operator", password)
    reports(at)
    assert OPEN not in {w.key for w in at.toggle}
    button(at, "Sign out of station").click().run()
    sign_in(at, "supervisor", password)
    start(at)
    assert 'class="fv-metal-grid"' in html(at)
    button(at, "Sign out of station").click().run()
    assert case.key not in repr(at.session_state.to_dict())
    sign_in(at, "reader", password)
    assert OPEN not in {w.key for w in at.toggle} and 'class="fv-metal-grid"' not in html(at)
