"""Cause evidence, scope, coverage, sign-out and exact case navigation with synthetic data."""

from dataclasses import replace

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_reinspection import archive, original
from test_reinspection_ui import find
from test_review_app import button
from test_root_cause import CONFIRM, SUSPECT, UNKNOWN, assess
from test_traceability import ITEM

from factoryvision.inference import cause_analysis as analysis
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference import visual_store as visual


def reports(at):
    at.run().selectbox("workspace_page").set_value("Reports").run()
    assert not at.exception


def overview(at):
    reports(at)
    at.toggle("cause_open").set_value(True).run()
    assert not at.exception


def html(at):
    assert not at.exception
    return "".join(x.proto.body for x in at.get("html"))


def contains(elements, text):
    return any(text in x.value for x in elements)


def choose(at, name, value):
    find(at.selectbox, name).set_value(value).run()
    assert not at.exception


def editor(at, finding, is_visual=False):
    find(at.toggle, "Investigate cause").set_value(True).run()
    if is_visual:
        choose(at, "Observed defect", finding.defect)
    assert find(at.selectbox, "Cause status").value is None
    choose(at, "Cause status", finding.status)
    if finding.cause:
        choose(at, "Cause category", finding.cause)
        if finding == CONFIRM:
            assert "Visual observation" not in find(at.selectbox, "Evidence reviewed").options
        choose(at, "Evidence reviewed", finding.basis)
    else:
        choose(at, "Reason unresolved", finding.basis)
    assert find(at.button, "Save assessment").disabled
    find(at.checkbox, "I reviewed" if finding != SUSPECT else "I am recording").check().run()
    assert not find(at.button, "Save assessment").disabled


@pytest.mark.parametrize("is_visual", [True, False])
def test_save_explicit_revision_change_basis_and_remove_attribution(source_app, is_visual):
    at, engine = source_app
    key = (archive if is_visual else original)(engine.root)
    reports(at)
    at.toggle("fv_visual_open" if is_visual else "manual_open").set_value(True).run()
    editor(at, CONFIRM, is_visual)
    choose(at, "Evidence reviewed", "Material test")
    assert find(at.button, "Save assessment").disabled
    choose(at, "Evidence reviewed", CONFIRM.basis)
    assert find(at.button, "Save assessment").disabled
    find(at.checkbox, "I reviewed").check().run()
    find(at.button, "Save assessment").click().run()
    assert not at.exception and contains(at.success, key[:12])
    assert contains(at.markdown, CONFIRM.label)
    editor(at, UNKNOWN, is_visual)
    find(at.button, "Save assessment").click().run()
    assert not at.exception and contains(at.markdown, "2 · Dent · Unknown")
    assert contains(at.markdown, CONFIRM.label)
    at.toggle("cause_open").set_value(True).run()
    at.radio("cause_measure").set_value(analysis.CONFIRMED).run()
    assert contains(at.info, "No cases qualify") and "Equipment fault" not in html(at)


def test_empty_and_unavailable_store_do_not_display_partial_counts(source_app, monkeypatch):
    at, engine = source_app
    overview(at)
    assert contains(at.info, "No eligible cases")
    assess(engine.root, SUSPECT)

    def unavailable(*a, **kw):
        raise visual.StorageError("private diagnostic")

    monkeypatch.setattr(visual, "inventory", unavailable)
    button(at, "Refresh analysis").click().run()
    assert contains(at.warning, "Analysis unavailable") and "Current cause status" not in html(at)
    assert not contains(at.warning, "private diagnostic")
    choose(at, "Case source", "Manual")
    assert "Current cause status" in html(at)


def test_rank_filter_drill_down_and_pagination(source_app):
    at, engine = source_app
    for i in range(11):
        assess(engine.root, CONFIRM, replace(ITEM, line=f"L{i:02d}"))
    target = assess(engine.root, replace(SUSPECT, defect="Crack"))
    assess(engine.root, UNKNOWN, None)
    archive(engine.root)
    overview(at)
    assert contains(at.caption, "Assessed 13/14 · Production codes 13/14")
    assert "Running %" in html(at) and "L10" not in html(at)
    find(at.number_input, "Group page").set_value(2).run()
    assert "L10" in html(at)
    at.radio("cause_measure").set_value(analysis.CONFIRMED).run()
    assert "Equipment fault" in html(at) and "Tool wear" not in html(at)
    choose(at, "Group by", "Production lot")
    assert "Product / lot" in html(at) and "LOT-007" in html(at)
    choose(at, "Defect filter", "Crack")
    assert contains(at.info, "No cases qualify")
    at.radio("cause_measure").set_value(analysis.SUSPECTED).run()
    assert "Tool wear" in html(at)
    button(at, "Open selected case").click().run()
    assert not at.exception and at.selectbox("manual_selection").value == target
    assert contains(at.markdown, "Suspected · Tool wear")


@pytest.mark.parametrize("stale", [False, True])
def test_open_untyped_visual_case_or_stop_on_concurrent_change(source_app, stale):
    at, engine = source_app
    key = archive(engine.root)
    original(engine.root)
    overview(at)
    choose(at, "Case source", "Visual")
    assert contains(at.info, "No cases qualify")
    if stale:
        token = visual.inventory(engine.root).token
        visual.investigate(engine.root, key, token, SUSPECT, acknowledged=True)
    button(at, "Open selected case").click().run()
    assert not at.exception
    if stale:
        assert contains(at.warning, "case changed or expired")
    else:
        assert find(at.toggle, "Investigate cause").label.endswith("Visual")


def test_stale_manual_assessment_cannot_overwrite_concurrent_revision(source_app):
    at, engine = source_app
    key = original(engine.root)
    reports(at)
    at.toggle("manual_open").set_value(True).run()
    editor(at, SUSPECT)
    (case,) = manual.cases(engine.root)
    manual.investigate(engine.root, key, case.version, CONFIRM, acknowledged=True)
    find(at.button, "Save assessment").click().run()
    assert not at.exception and contains(at.warning, "Assessment not saved")
    assert len(manual.cases(engine.root)[0].causes) == 1


def test_sign_in_and_handover_restrict_aggregate_and_confirmation(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        key = original(engine.root)
    sign_in(at.run(), "operator", password)
    reports(at)
    assert "cause_open" not in {x.key for x in at.toggle}
    at.toggle("manual_open").set_value(True).run()
    editor(at, SUSPECT)
    assert "Confirmed" not in find(at.selectbox, "Cause status").options
    find(at.button, "Save assessment").click().run()
    assert contains(at.markdown, "Suspected · Tool wear")
    button(at, "Sign out of station").click().run()
    assert key not in repr(at.session_state.to_dict())
    sign_in(at, "supervisor", password)
    overview(at)
    button(at, "Open selected case").click().run()
    editor(at, CONFIRM)
    find(at.button, "Save assessment").click().run()
    assert contains(at.markdown, "Confirmed · Equipment fault")
    button(at, "Sign out of station").click().run()
    sign_in(at, "reader", password)
    at.toggle("manual_open").set_value(True).run()
    assert not at.exception and contains(at.markdown, "Confirmed · Equipment fault")
    assert not any(
        t.label.startswith("Investigate cause") or t.key == "cause_open" for t in at.toggle
    )
    button(at, "Sign out of station").click().run()
    assert key not in repr(at.session_state.to_dict())


def test_refresh_drops_disappearing_defect_and_category(source_app):
    at, engine = source_app
    assess(engine.root, SUSPECT)
    key = assess(engine.root, replace(CONFIRM, defect="Crack"))
    overview(at)
    choose(at, "Defect filter", "Crack")
    at.radio("cause_measure").set_value(analysis.CONFIRMED).run()
    case = next(c for c in manual.cases(engine.root) if c.key == key)
    manual.remove(engine.root, key, case.version, confirmed=True)
    button(at, "Refresh analysis").click().run()
    assert not at.exception and contains(at.caption, "1 in scope")
    assert find(at.selectbox, "Defect filter").value == "All types"
    assert contains(at.info, "No cases qualify")
    assert key not in repr(find(at.selectbox, "Case to open").value)


def test_zero_linked_matches_still_shows_coverage_for_known_groups(source_app):
    at, engine = source_app
    assess(engine.root, CONFIRM, None)
    assess(engine.root, UNKNOWN)
    original(engine.root)
    overview(at)
    at.radio("cause_measure").set_value(analysis.CONFIRMED).run()
    assert contains(at.caption, "0/1 matching cases")
    assert contains(at.info, "No matching cases have production codes")
    assert "LINE_3" in html(at) and "<td>0 / 2</td><td>1 / 2</td>" in html(at)


def test_different_revision_keeps_case_selection_on_refresh(source_app):
    at, engine = source_app
    keys = [original(engine.root) for _ in range(2)]
    overview(at)
    first, second = manual.cases(engine.root)
    assert first.key in keys and second.key in keys
    choose(at, "Case to open", ("Manual", second.key))
    manual.investigate(engine.root, first.key, first.version, SUSPECT, acknowledged=True)
    button(at, "Refresh analysis").click().run()
    assert not at.exception and find(at.selectbox, "Case to open").value == ("Manual", second.key)
    button(at, "Open selected case").click().run()
    assert at.selectbox("manual_selection").value == second.key
    assert contains(at.caption, "Opened from root cause analysis")
    find(at.toggle, "Investigate cause").set_value(True).run()
    assert contains(at.caption, "including repair uploads")
