"""Exercise real history controls with fabricated inference and temporary SQLite files."""

import pytest
from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_app import run_button
from test_reporting import snapshot
from test_review_app import button
from test_workbench_ui import fabricated_inspection_app as fabricated_inspection_app

from factoryvision.demo import build_demo
from factoryvision.inference import inspection_history as h


def enable(at):
    button(at, "Inspection history").click().run()
    assert at.selectbox("workspace_page").value == "Reports" and not at.exception
    button(at, "Enable saving this session").click().run()
    assert at.session_state["fv_history_mode"] == "save"


def upload(at, page):
    button(at, page).click().run()
    photo = ("sensitive-filename.png", build_demo().images[0], "image/png")
    at.file_uploader[0].set_value([photo, photo] if page == "Batch" else photo).run()
    if page == "Compare":
        choices = (
            ["autoencoder", "spatial_mean"]
            if at.selectbox[0].value == "Cashew"
            else ["Convolutional Autoencoder", "Feature-Memory Detector"]
        )
        at.multiselect[0].set_value(choices).run()
    at.checkbox[0].check().run()
    assert not at.exception and not run_button(at).disabled


@pytest.mark.parametrize("category", ["Cashew", "MetalParts (experimental)"])
@pytest.mark.parametrize("page", ["Inspect", "Compare", "Batch"])
def test_new_action_only_one_record_after_reruns(
    fabricated_inspection_app, tmp_path, category, page
):
    at, calls = fabricated_inspection_app
    at.selectbox[0].set_value(category).run()
    enable(at)
    upload(at, page)
    assert not (tmp_path / h.FILE).exists()
    run_button(at).click().run()
    assert not at.exception and not at.error
    count = 1 if page == "Inspect" else 2
    assert len(calls) == count
    (row,) = h.browse(tmp_path).runs
    assert row.workflow == page and row.inputs == (2 if page == "Batch" else 1)
    assert len(row.measurements) == count
    assert b"sensitive-filename" not in (tmp_path / h.FILE).read_bytes()
    at.run()
    button(at, "Reports").click().run()
    assert not at.exception and not at.error
    button(at, "Refresh history").click().run()
    assert any(row.run_id in item.value for item in at.text)
    button(at, "Pause saving").click().run()
    button(at, "Close history").click().run()
    assert at.session_state["fv_history_mode"] == "closed"
    assert h.browse(tmp_path).count == 1 and len(calls) == count
    assert not at.exception


def test_pause_in_inspect_preserves_preview_and_consent(fabricated_inspection_app, tmp_path):
    at, calls = fabricated_inspection_app
    enable(at)
    upload(at, "Inspect")
    button(at, "History on · Pause saving").click().run()
    assert at.session_state["fv_history_mode"] == "read"
    assert not run_button(at).disabled and not at.exception
    run_button(at).click().run()
    assert len(calls) == 1 and not (tmp_path / h.FILE).exists()


def test_explicit_opt_in_and_no_demo_records(fabricated_inspection_app, tmp_path):
    at, _ = fabricated_inspection_app
    upload(at, "Inspect")
    run_button(at).click().run()
    assert not (tmp_path / h.FILE).exists()
    button(at, "Overview").click().run()
    enable(at)
    button(at, "Demo").click().run()
    button(at, "Generate synthetic demo").click().run()
    assert not at.exception and not (tmp_path / h.FILE).exists()
    button(at, "Reports").click().run()
    button(at, "Pause saving").click().run()
    upload(at, "Inspect")
    run_button(at).click().run()
    assert not at.exception and not (tmp_path / h.FILE).exists()


@pytest.mark.parametrize("page", ["Inspect", "Batch"])
def test_storage_failure_leaves_usable_results_without_replay(
    fabricated_inspection_app, tmp_path, monkeypatch, page
):
    at, calls = fabricated_inspection_app
    enable(at)

    def interrupted(*args):
        raise OSError("private-machine-filename")

    monkeypatch.setattr(h, "append", interrupted)
    upload(at, page)
    run_button(at).click().run()
    at.run()
    assert not at.exception and not at.error
    assert any("Saving paused" in w.value for w in at.warning)
    assert all("private-machine" not in w.value for w in at.warning)
    assert at.session_state["fv_history_mode"] == "read"
    if page == "Batch":
        assert "batch_exports" in at.session_state and len(calls) == 2
    else:
        assert at.session_state["results"] and len(calls) == 1
    assert not (tmp_path / h.FILE).exists()


def test_read_filter_and_delete_only_confirmed_run(app, tmp_path):
    at, _ = app
    for _ in range(11):
        h.append(tmp_path, h.from_batch(snapshot()))
    at.run()
    button(at, "Reports").click().run()
    button(at, "Open local history").click().run()
    button(at, "Older runs").click().run()
    assert button(at, "Older runs").disabled
    button(at, "Newer runs").click().run()
    category = next(s for s in at.selectbox if s.label == "Saved category")
    category.set_value("metalparts").run()
    assert any("No saved runs match" in item.value for item in at.info)
    next(s for s in at.selectbox if s.label == "Saved category").set_value("cashew").run()
    delete = next(b for b in at.button if b.label.startswith("Delete run "))
    assert delete.disabled
    next(c for c in at.checkbox if "permanent deletion" in c.label).check().run()
    button(at, delete.label).click().run()
    assert h.browse(tmp_path).count == 10 and not at.exception
    assert any("Deletion complete" in x.value for x in at.success)


def test_overview_reads_only_while_open_and_handles_unavailable_storage(app, tmp_path):
    at, _ = app
    h.append(tmp_path, h.from_batch(snapshot()))
    h.append(tmp_path, h.from_batch(snapshot("metalparts", "metalparts_autoencoder")))
    at.run()
    assert not any("Last 7 days" in c.value for c in at.caption)
    button(at, "Inspection history").click().run()
    button(at, "Overview").click().run()
    assert any("2 saved runs · 2 inputs scored" in c.value for c in at.caption)
    assert not at.exception
    (tmp_path / h.FILE).write_bytes(b"private information")
    at.run()
    assert any("Saved activity unavailable" in w.value for w in at.warning)
    button(at, "Inspection history").click().run()
    assert any("History unavailable" in e.value for e in at.error)
    button(at, "Close history").click().run()
    button(at, "Overview").click().run()
    assert not at.exception and not at.warning
