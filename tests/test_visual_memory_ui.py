"""Visual archive workflow through the native app with fabricated evidence only."""

import pytest
from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_app import run_button
from test_history_ui import upload
from test_launch_readiness import source_app as source_app
from test_memory_ui import toggle
from test_review_app import button, review_widget, save
from test_visual_store import add
from test_visual_store import clock as clock
from test_workbench_ui import fabricated_inspection_app as fabricated_inspection_app

from factoryvision.inference import inspection_history
from factoryvision.inference import visual_case as case
from factoryvision.inference import visual_store as store

PREPARE = "Prepare a visual case"
OPEN = "Open visual memory"
SAVE = "Save to Defect Memory"
SHOW = "Show saved visuals"


def control(at, kind, label):
    return review_widget(at, kind, label)


def consent(at, prefix):
    return next(x for x in at.checkbox if x.label.startswith(prefix))


def prepare(at):
    toggle(at, PREPARE).set_value(True).run()
    control(at, "number_input", "Part group").set_value(42)
    control(at, "number_input", "Setup group").set_value(4)
    control(at, "selectbox", "Operator observation").set_value(case.FOLLOW_UP).run()
    assert not at.exception and button(at, SAVE).disabled


def store_case(at):
    consent(at, "I may keep this case").check().run()
    button(at, SAVE).click().run()
    assert not at.exception and any("Saved case" in s.value for s in at.success)


def reports(at):
    button(at, "Reports").click().run()
    toggle(at, OPEN).set_value(True).run()
    assert not at.exception


@pytest.mark.parametrize("workflow", ["Inspect", "Compare", "Batch"])
@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
def test_opt_in_and_review_to_reports_no_reexecution(
    fabricated_inspection_app, tmp_path, workflow, category
):
    at, calls = fabricated_inspection_app
    at.selectbox[0].set_value(category).run()
    upload(at, workflow)
    run_button(at).click().run()
    ran = len(calls)
    assert not any(t.label == PREPARE for t in at.toggle)
    index = int(workflow != "Inspect")
    if index:
        control(at, "selectbox", "Result to review").set_value(index).run()
    bundle = save(at, "batch" if workflow == "Batch" else "single", index=index)
    record = bundle.records[index]
    assert not toggle(at, PREPARE).value
    prepare(at)
    assert not (tmp_path / store.FILE).exists()
    store_case(at)
    button(at, SAVE).click().run()
    assert any("already saved" in w.value for w in at.warning)
    assert not (tmp_path / inspection_history.FILE).exists()
    current = store.inventory(tmp_path)
    (entry,) = current.entries
    assert entry.info.evidence == record.evidence
    assert entry.info.source == ("Upload" if workflow == "Inspect" else workflow)
    assert entry.info.part == 42 and entry.info.setup == 4
    assert record.comment.encode() not in (tmp_path / store.FILE).read_bytes()
    reports(at)
    assert not toggle(at, SHOW).value
    toggle(at, SHOW).set_value(True).run()
    assert not at.exception and any("Crop brightness" in t.value for t in at.caption)
    assert len(calls) == ran and store.inventory(tmp_path) == current


def test_changed_region_groups_and_revision_revoke_permission(fabricated_inspection_app, tmp_path):
    at, calls = fabricated_inspection_app
    upload(at, "Inspect")
    run_button(at).click().run()
    save(at)
    prepare(at)
    consent(at, "I may keep this case").check().run()
    control(at, "slider", "Horizontal region (%)").set_range(0, 100).run()
    assert not any(b.label == SAVE for b in at.button)
    control(at, "slider", "Horizontal region (%)").set_range(10, 55).run()
    assert button(at, SAVE).disabled
    consent(at, "I may keep this case").check().run()
    control(at, "number_input", "Setup group").set_value(15).run()
    assert button(at, SAVE).disabled
    consent(at, "I may keep this case").check().run()
    save(at, note="Updated")
    assert not toggle(at, PREPARE).value and not any(b.label == SAVE for b in at.button)
    assert len(calls) == 1 and not (tmp_path / store.FILE).exists()


def test_expiry_runs_on_start_even_with_history_closed_and_no_models(tmp_path, clock, source_app):
    key = add(tmp_path)
    clock(30)
    at, _ = source_app
    at.run()
    assert not at.exception and not store.inventory(tmp_path).entries[0].has_crop
    reports(at)
    toggle(at, SHOW).set_value(True).run()
    assert not at.exception and any("30-day crop has expired" in i.value for i in at.info)
    assert button(at, "Pin as reference").disabled
    consent(at, "I may keep this map").check().run()
    button(at, "Pin as reference").click().run()
    assert not at.exception and button(at, "Renew reference").disabled
    assert not store.inventory(tmp_path).entries[0].has_crop
    assert store.inventory(tmp_path).entries[0].key == key
    clock(210)
    button(at, "Refresh visual memory").click().run()
    assert any("No saved visual cases" in i.value for i in at.info)
    assert not any(t.label == SHOW for t in at.toggle)


def test_confirm_exact_scope_and_preserve_other_history(tmp_path, source_app):
    from test_history_export import seed

    seed(tmp_path)
    unchanged = (tmp_path / inspection_history.FILE).read_bytes()
    add(tmp_path)
    add(tmp_path)
    at, _ = source_app
    reports(at.run())
    assert button(at, "Delete case").disabled
    consent(at, "I confirm permanent deletion of case").check().run()
    add(tmp_path)
    button(at, "Delete case").click().run()
    assert not at.exception and len(store.inventory(tmp_path).entries) == 3
    assert button(at, "Delete case").disabled
    consent(at, "I confirm permanent deletion of case").check().run()
    button(at, "Delete case").click().run()
    assert not at.exception and len(store.inventory(tmp_path).entries) == 2
    control(at, "radio", "Delete from visual memory").set_value("All visual cases").run()
    assert button(at, "Clear visual memory").disabled
    consent(at, "I confirm permanent deletion of all").check().run()
    button(at, "Clear visual memory").click().run()
    assert not at.exception and not store.inventory(tmp_path).entries
    assert (tmp_path / inspection_history.FILE).read_bytes() == unchanged


def test_no_automatic_writes_or_synthetic_demo_save(tmp_path, source_app):
    at, _ = source_app
    reports(at.run())
    assert not (tmp_path / store.FILE).exists()
    button(at, "Demo").click().run()
    button(at, "Generate synthetic demo").click().run()
    save(at, "demo")
    assert not at.exception and not any(t.label in (OPEN, PREPARE) for t in at.toggle)
    assert not (tmp_path / store.FILE).exists()


def test_unavailable_optional_grid_does_not_invalidate_batch(
    fabricated_inspection_app, tmp_path, monkeypatch
):
    from factoryvision.inference import batch

    def unavailable(*args):
        raise case.InvalidCase

    at, calls = fabricated_inspection_app
    upload(at, "Batch")
    monkeypatch.setattr(batch, "compact_map", unavailable)
    run_button(at).click().run()
    assert not at.exception and len(calls) == 2
    assert all(
        r.status == "inspected" and r.detail.grid is None
        for r in at.session_state["batch_report"].rows
    )
    save(at, "batch")
    toggle(at, PREPARE).set_value(True).run()
    control(at, "number_input", "Part group").set_value(7)
    control(at, "number_input", "Setup group").set_value(3)
    control(at, "selectbox", "Operator observation").set_value(case.FOLLOW_UP).run()
    assert not at.exception and not any(b.label == SAVE for b in at.button)
    assert any("Preview unavailable" in w.value for w in at.warning)
    assert not (tmp_path / store.FILE).exists()


def test_unknown_database_keeps_workbench_available(tmp_path, source_app):
    path = tmp_path / store.FILE
    path.parent.mkdir()
    path.write_bytes(b"private host")
    at, _ = source_app
    reports(at.run())
    assert not at.exception and any("could not be verified" in w.value for w in at.warning)
    assert all("private host" not in w.value for w in at.warning)
    assert path.read_bytes() == b"private host"


def test_invalid_preview_never_offers_save(fabricated_inspection_app, monkeypatch, tmp_path):
    at, _ = fabricated_inspection_app
    upload(at, "Inspect")
    run_button(at).click().run()
    save(at)

    def invalid(*a, **kw):
        raise ValueError("private path")

    monkeypatch.setattr(case, "prepare", invalid)
    toggle(at, PREPARE).set_value(True).run()
    control(at, "number_input", "Part group").set_value(1)
    control(at, "number_input", "Setup group").set_value(1)
    control(at, "selectbox", "Operator observation").set_value(case.FOLLOW_UP).run()
    assert not at.exception and not any(b.label == SAVE for b in at.button)
    assert any("Preview unavailable" in w.value for w in at.warning)
    assert not (tmp_path / store.FILE).exists()
