"""End-to-end reports with generated uploads. Inference and model loading are forbidden."""

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_launch_readiness import source_app as source_app
from test_reinspection import DECISION, archive, original, picture
from test_review_app import button
from test_traceability import LABEL
from test_traceability_ui import labels

from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference import visual_store as visual


def find(elements, label):
    (element,) = [x for x in elements if x.label.startswith(label)]
    return element


def open_case(at, visual_case):
    at.selectbox("workspace_page").set_value("Reports").run()
    at.toggle("fv_visual_open" if visual_case else "manual_open").set_value(True).run()
    find(at.toggle, "Reinspect after repair").set_value(True).run()
    assert not at.exception
    find(at.selectbox, "Post-repair entry method").set_value("QR").run()


def start(at):
    find(at.text_input, "QR label").set_value(LABEL.replace("|AM|", "|PM|")).run()
    find(at.selectbox, "Corrective action").set_value("Polishing").run()
    find(at.checkbox, "I checked the physical").check().run()
    assert not at.exception and at.file_uploader


def upload(at, payload=None):
    find(at.file_uploader, "Post-repair image").set_value(
        ("new.png", payload or picture(False), "image/png")
    ).run()
    assert not find(at.checkbox, "I have permission").value
    find(at.checkbox, "I have permission").check().run()
    assert not at.exception


def ready(at):
    upload(at)
    assert len(at.image) >= 3
    assert "Human conclusion" not in [w.label for w in at.selectbox]
    find(at.checkbox, "Camera position").check().run()
    assert "Human conclusion" not in [w.label for w in at.selectbox]
    find(at.checkbox, "I checked the overlay").check().run()
    find(at.selectbox, "Human conclusion").set_value("No longer visible").run()
    assert find(at.button, "Save reinspection").disabled
    find(at.checkbox, "I confirm this conclusion").check().run()
    assert not find(at.button, "Save reinspection").disabled


@pytest.mark.parametrize("visual_case", [False, True])
def test_complete_reinspection_and_reopen_from_trace_search(source_app, visual_case):
    at, engine = source_app
    key = (archive if visual_case else original)(engine.root)
    open_case(at.run(), visual_case)
    find(at.text_input, "QR label").set_value(LABEL.replace("00012", "12")).run()
    assert any("must match" in item.value for item in at.warning)
    assert not at.file_uploader
    start(at)
    ready(at)
    find(at.button, "Save reinspection").click().run()
    assert not at.exception and not at.file_uploader and at.success
    assert any("Polishing" in x.value and "No longer visible" in x.value for x in at.markdown)
    assert not any(w.label.startswith("Reinspect after") for w in at.toggle)
    find(at.toggle, "Show before and after").set_value(True).run()
    assert len(at.image) == (3 if visual_case else 4)
    at.toggle("fv_visual_open" if visual_case else "manual_open").set_value(False).run()
    at.toggle("production_open").set_value(True).run()
    at.text_input("production_search_serial").set_value("00012").run()
    button(at, "Find records").click().run()
    assert any("Polishing" in x.value for x in at.text)
    button(at, "Show in Visual memory" if visual_case else "Show in Manual cases").click().run()
    assert not at.exception
    assert find(at.selectbox, "Visual case" if visual_case else "Manual case").value == key
    assert find(at.toggle, "Show before and after")


def test_retake_clear_and_consent_bound_to_view(source_app):
    at, engine = source_app
    original(engine.root)
    open_case(at.run(), False)
    start(at)
    upload(at, picture())
    assert any("Identical" in w.value for w in at.warning)
    upload(at, picture(False, (650, 480)))
    assert any("original frame size" in w.value for w in at.warning)
    ready(at)
    find(at.selectbox, "Human conclusion").set_value("Inconclusive").run()
    assert find(at.button, "Save reinspection").disabled
    upload(at, picture(False, blank=True))
    assert not any(name.startswith("Save reinspection") for name in labels(at))
    find(at.button, "Clear reinspection").click().run()
    assert not at.file_uploader and len(at.image) == 1 and not at.exception
    assert not manual.cases(engine.root)[0].repair


def test_stale_case_changed_during_confirmation(source_app):
    at, engine = source_app
    key = archive(engine.root)
    open_case(at.run(), True)
    start(at)
    ready(at)
    view = visual.inventory(engine.root)
    visual.pin(engine.root, view.token, key, confirmed=True)
    find(at.button, "Save reinspection").click().run()
    assert not at.exception and not any(name.startswith("Save reinspection") for name in labels(at))
    assert any("Reinspection was not saved" in x.value for x in at.warning)
    assert not visual.inventory(engine.root).entries[0].repair


def test_reader_browse_only_and_signout(source_app, station):
    at, engine = source_app
    users, password = station
    with access.bind(engine.root, users["operator"]):
        key = original(engine.root)
        (m,) = manual.cases(engine.root)
    sign_in(at.run(), "reader", password)
    at.toggle("manual_open").set_value(True).run()
    assert not any(w.label.startswith("Reinspect after") for w in at.toggle)
    with access.bind(engine.root, users["supervisor"]):
        manual.reinspect(engine.root, key, m.version, picture(False), DECISION)
    at.run()
    find(at.toggle, "Show before and after").set_value(True).run()
    assert not at.file_uploader and len(at.image) == 4
    assert not any(name.startswith("Save reinspection") for name in labels(at))
    button(at, "Sign out of station").click().run()
    assert not at.image and not at.exception
    assert key not in repr(at.session_state.to_dict())


def test_no_legacy_part_guessing_or_draft_leak_on_other_case(source_app):
    at, engine = source_app
    legacy = original(engine.root, traced=False)
    original(engine.root)
    open_case(at.run(), False)
    start(at)
    ready(at)
    at.selectbox("manual_selection").set_value(legacy).run()
    assert (
        not any(name.startswith("Save reinspection") for name in labels(at))
        and not at.file_uploader
    )
    assert not any(w.label.startswith("Reinspect after") for w in at.toggle)
    assert all(not case.repair for case in manual.cases(engine.root))


def test_second_linked_record_remains_selected_after_reinspection(source_app):
    at, engine = source_app
    key = original(engine.root)
    archive(engine.root)
    at.run().selectbox("workspace_page").set_value("Reports").run()
    at.toggle("production_open").set_value(True).run()
    at.text_input("production_search_serial").set_value("00012").run()
    button(at, "Find records").click().run()
    find(at.selectbox, "Linked record").set_value(1).run()
    button(at, "Show in Manual cases").click().run()
    assert at.selectbox("manual_selection").value == key
    find(at.toggle, "Reinspect after repair").set_value(True).run()
    find(at.selectbox, "Post-repair entry method").set_value("QR").run()
    start(at)
    ready(at)
    find(at.button, "Save reinspection").click().run()
    assert not at.exception and find(at.selectbox, "Linked record").value == 1
    assert any(code.value == key for code in at.code)
    assert any("Polishing" in t.value for t in at.text)
    assert len(at.success) == 1
