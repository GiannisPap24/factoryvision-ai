"""The generated high-resolution exercise is isolated from uploads and study work."""

import json

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_dataset_manager_ui import open_task
from test_inspection_access import station as station
from test_inspection_access_ui import sign_in
from test_language import switch
from test_launch_readiness import source_app as source_app
from test_review_app import button
from test_shift_ui import buttons

from factoryvision.app import dataset_manager_ui as panel
from factoryvision.app import dataset_resolution_ui as ui
from factoryvision.app import language
from factoryvision.domain import resolution as geo
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_resolution as service
from factoryvision.inference import uploads

DOWNLOAD = "Download resolution report (JSON)"


def exports(monkeypatch):
    collected = []

    def capture(root, payload):
        collected.append(json.loads(payload))
        return lambda: payload

    monkeypatch.setattr(panel, "evidence_download", capture)
    return collected


def quality(at):
    assert not at.exception
    return next(
        x.proto.body
        for x in at.get("html")
        if 'class="fv-label-rows fv-resolution-rows"' in x.proto.body
    )


def test_modes_keep_source_identity_and_update_report(source_app, monkeypatch):
    evidence = exports(monkeypatch)

    def forbidden(*args, **kwargs):
        pytest.fail("A resolution rehearsal must never decode user images or propose a study.")

    monkeypatch.setattr(uploads, "decode_upload", forbidden)
    monkeypatch.setattr(ds, "candidate", forbidden)
    monkeypatch.setattr(ds, "build", forbidden)
    at, _ = source_app
    open_task(at, panel.RESOLUTION)
    assert not at.file_uploader and not at.camera_input
    assert buttons(at) == [DOWNLOAD] and evidence[-1] == service.inspect()[0]
    assert "1256 × 1057" in quality(at) and "R1-4" in quality(at)
    at.radio(ui.PREFIX + "mode").set_value("Half resolution").run()
    assert "R1-H" in quality(at) and "R1-4" not in quality(at)
    assert evidence[-1] == service.inspect(geo.HALF)[0]
    assert any("absent from" in text.value for text in at.caption)
    assert all(img.caption and img.alt for group in at.image for img in group.proto.imgs)
    switch(at, "el")
    assert buttons(at) == [language.GREEK[DOWNLOAD]]
    assert "Φωτεινότητα" in quality(at)
    assert any("λείπει" in text.value for text in at.caption)
    assert evidence[-1] == service.inspect(geo.HALF)[0]
    at.radio(ui.PREFIX + "mode").set_value("Original frame").run()
    assert "2448 × 2050" in quality(at)
    assert evidence[-1] == service.inspect(geo.ORIGINAL)[0]
    assert any("2,5 MP" in w.value for w in at.warning)


def test_removed_tile_shift_and_empty_state_do_not_show_stale_download(source_app, monkeypatch):
    evidence = exports(monkeypatch)
    at, _ = source_app
    open_task(at, panel.RESOLUTION)
    at.checkbox(ui.PREFIX + "R1-4").uncheck().run()
    assert "R1-4" not in quality(at)
    assert any("outside" in info.value for info in at.info)
    at.toggle(ui.PREFIX + "offset").set_value(True).run()
    assert "Misaligned" in quality(at)
    assert evidence[-1] == service.inspect(selected=geo.TILE_CODES[:3], shifted=True)[0]
    switch(at, "el")
    assert not at.checkbox(ui.PREFIX + "R1-4").value
    assert "Κάτω δεξιά" in at.checkbox(ui.PREFIX + "R1-4").label
    assert "Εκτός θέσης" in quality(at)
    assert any("δεν ευθυγραμμίζεται" in item.value for item in at.warning)
    count = len(evidence)
    for code in geo.TILE_CODES[:3]:
        at.checkbox(ui.PREFIX + code).uncheck()
    at.run()
    assert not at.exception and not buttons(at) and len(evidence) == count
    assert not any(
        'class="fv-label-rows fv-resolution-rows"' in item.proto.body for item in at.get("html")
    )
    assert any("τουλάχιστον ένα τμήμα" in item.value for item in at.info)
    at.selectbox(panel.TASK).set_value(panel.LABELS).run()
    assert not at.exception and not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())


def test_resolution_role_and_signout(source_app, station):
    at, _ = source_app
    _, password = station
    sign_in(at.run(), "supervisor", password)
    open_task(at, panel.RESOLUTION)
    assert buttons(at) == [DOWNLOAD]
    button(at, "Sign out of station").click().run()
    assert not any(k.startswith(ui.PREFIX) for k in at.session_state.to_dict())
    sign_in(at, "operator", password)
    at.selectbox("workspace_page").set_value("Reports").run()
    at.radio("fv_reports_area").set_value("Research").run()
    assert not at.exception and not any(r.key == panel.TASK for r in at.selectbox)
    assert DOWNLOAD not in buttons(at)


def test_all_resolution_warnings_are_localized():
    for value in (
        *ui.CHOICES,
        *ui.FLAGS.values(),
        panel.RESOLUTION,
        DOWNLOAD,
        "Generated resolution examples are excluded from study proposals.",
    ):
        assert language.GREEK[value] != value
