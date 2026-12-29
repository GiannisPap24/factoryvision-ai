"""Read-only score retrieval from fabricated history and local review files."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from streamlit.testing.v1 import AppTest
from test_app import app as app
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_app import run_button
from test_defect_memory import reviewed
from test_history_export import seed, select
from test_history_ui import enable, upload
from test_launch_readiness import source_app as source_app
from test_reporting import snapshot
from test_review import records
from test_review_app import button, isolated_review, save
from test_workbench_ui import fabricated_inspection_app as fabricated_inspection_app

from factoryvision.inference import inspection_history as h
from factoryvision.inference import review as rv

FIND = "Find earlier saved scores"
GAP = "Earlier result by absolute score gap"
USE = "Use my review files"


def toggle(at, label):
    return next(t for t in at.toggle if t.label == label)


def _file(record):
    return ("test.json", rv.json_bytes((record,)), "application/json")


def _results(at):
    assert not at.exception
    return [s for s in at.selectbox if s.label == GAP]


def _reports(source_app):
    at, _ = source_app
    return at.run().selectbox("workspace_page").set_value("Reports").run()


def test_saved_search_across_pages_excludes_self_and_resets_after_filter_or_append(
    source_app, tmp_path
):
    base = h.from_batch(snapshot())
    start = datetime(2026, 1, 1, tzinfo=UTC)
    for i in range(12):
        h.append(
            tmp_path,
            replace(
                base,
                run_id=f"{i:032x}",
                recorded=(start + timedelta(days=i)).isoformat(timespec="microseconds"),
            ),
        )
    db = tmp_path / h.FILE
    initial = db.read_bytes()
    at = _reports(source_app)
    assert not at.file_uploader and not _results(at)
    button(at, "Open local history").click().run()
    toggle(at, FIND).set_value(True).run()
    assert len(select(at, GAP).options) == 11 and "0" * 32 in select(at, GAP).options[-1]
    select(at, GAP).set_value(10).run()
    assert any("Earlier · " + "0" * 32 in t.value for t in at.text)
    assert db.read_bytes() == initial
    button(at, "Older runs").click().run()
    assert not _results(at) and not toggle(at, FIND).value
    toggle(at, FIND).set_value(True).run()
    assert len(select(at, GAP).options) == 1
    select(at, "Workflow").set_value("Batch").run()
    assert not toggle(at, FIND).value
    toggle(at, FIND).set_value(True).run()
    h.append(tmp_path, base)
    button(at, "Refresh history").click().run()
    assert not _results(at) and not toggle(at, FIND).value
    button(at, "Close history").click().run()
    assert not any(t.label == FIND for t in at.toggle)


def test_one_method_at_a_time_and_stale_query_fails_closed(source_app, tmp_path, monkeypatch):
    _, _, c, _ = seed(tmp_path)
    at = _reports(source_app)
    button(at, "Open local history").click().run()
    select(at, "Run details").set_value(c.run_id).run()
    toggle(at, FIND).set_value(True).run()
    assert not _results(at)
    select(at, "Reference input and method").set_value(1).run()
    assert len(select(at, GAP).options) == 1

    def stale(*_):
        raise h.HistoryError("private details")

    monkeypatch.setattr(h, "export_selection", stale)
    at.run()
    assert not _results(at) and at.error and "private" not in at.error[0].value


def test_history_limit_and_minimum(source_app, tmp_path):
    a, b, c, d = seed(tmp_path)
    at = _reports(source_app)
    button(at, "Open local history").click().run()
    select(at, "Workflow").set_value("Compare").run()
    assert any("at least two saved runs" in i.value for i in at.info)
    for n in range(h.EXPORT_LIMIT - 3):
        h.append(tmp_path, replace(a, run_id=f"{n:032x}"))
    select(at, "Workflow").set_value(None).run()
    assert any("Narrow the history filters" in i.value for i in at.info)
    assert not _results(at) and not any(t.label == FIND for t in at.toggle)


def test_review_files_stay_separate_no_notes_no_history_no_implicit_reuse(source_app, tmp_path):
    at = _reports(source_app)
    toggle(at, USE).set_value(True).run()
    a, b, c = reviewed(1), reviewed(2, decision=rv.Decision.NEEDS_FURTHER_REVIEW), reviewed(3)
    at.file_uploader[0].set_value([_file(a), _file(c), _file(b)]).run()
    assert not at.error and len(select(at, GAP).options) == 2
    assert b.evidence.inspection_id in " ".join(t.value for t in at.text)
    assert not any(
        "Never display" in t.value for kind in (at.text, at.markdown, at.caption) for t in kind
    )
    toggle(at, "Follow-up decisions only").set_value(True).run()
    assert len(select(at, GAP).options) == 1
    select(at, "Reference review").set_value(1).run()
    assert not _results(at)
    at.file_uploader[0].set_value([_file(a), _file(a)]).run()
    assert not _results(at) and "No results loaded" in at.error[0].value
    at.file_uploader[0].set_value([_file(a)]).run()
    assert any("second reviewed" in i.value for i in at.info)
    at.file_uploader[0].set_value([_file(records()[0])]).run()
    assert any("No saved decisions" in i.value for i in at.info)
    button(at, "Clear review files").click().run()
    assert not at.file_uploader and not toggle(at, USE).value
    toggle(at, USE).set_value(True).run()
    assert not at.file_uploader[0].value and not _results(at)
    assert not (tmp_path / h.FILE).exists() and not at.get("download_button")


def test_active_review_does_not_change_with_memory_or_allow_self_match(tmp_path):
    at = AppTest.from_function(isolated_review, args=(snapshot(),)).run()
    saved = save(at, "batch")
    toggle(at, "Compare with review files").set_value(True).run()
    earlier = reviewed(1)
    at.file_uploader[0].set_value([_file(saved.records[0]), _file(earlier)]).run()
    assert len(select(at, GAP).options) == 1
    assert any("Same ID 1" in c.value for c in at.caption)
    assert at.session_state["fv_review_batch_bundle"] is saved
    assert not (tmp_path / h.FILE).exists()
    toggle(at, "Compare with review files").set_value(False).run()
    assert not at.file_uploader and not _results(at)


def test_demo_cannot_see_review_files_or_history_search(source_app):
    at = _reports(source_app)
    toggle(at, USE).set_value(True).run()
    at.file_uploader[0].set_value([_file(reviewed(1)), _file(reviewed(2))]).run()
    assert _results(at)
    at.selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    assert not at.file_uploader and not any(t.label in (USE, FIND) for t in at.toggle)
    at.selectbox("workspace_page").set_value("Reports").run()
    assert not toggle(at, USE).value and not _results(at)


@pytest.mark.parametrize("workflow", ["Inspect", "Batch", "Compare"])
@pytest.mark.parametrize("saving", [False, True])
def test_search_while_reviewing_preserves_current_result_and_excludes_own_event(
    fabricated_inspection_app, tmp_path, workflow, saving
):
    a, b, c, d = seed(tmp_path)
    at, calls = fabricated_inspection_app
    enable(at)
    if not saving:
        button(at, "Pause saving").click().run()
    upload(at, workflow)
    run_button(at).click().run()
    count = len(calls)
    scope = "batch" if workflow == "Batch" else "single"
    key = f"fv_review_{scope}_bundle"
    bundle = at.session_state[key]
    db = tmp_path / h.FILE
    initial = db.read_bytes()
    assert h.browse(tmp_path).count == 4 + int(saving)
    toggle(at, "Search earlier local runs").set_value(True).run()
    assert not at.exception and not at.error
    assert len(select(at, GAP).options) == 3
    assert at.session_state[key] is bundle
    if workflow == "Compare":
        select(at, "Result to review").set_value(1).run()
        assert len(select(at, GAP).options) == 1
    assert count == len(calls) and db.read_bytes() == initial
    if workflow == "Batch":
        button(at, "Reports").click().run()
        button(at, "Close history").click().run()
        assert not _results(at) and not any(
            t.label == "Search earlier local runs" for t in at.toggle
        )
    else:
        button(at, "Clear image and results").click().run()
        assert not _results(at) and key not in at.session_state


def test_default_inspection_and_unavailable_history(
    fabricated_inspection_app, tmp_path, monkeypatch
):
    at, calls = fabricated_inspection_app
    upload(at, "Inspect")
    run_button(at).click().run()
    assert not any(t.label == "Search earlier local runs" for t in at.toggle)
    button(at, "Reports").click().run()
    button(at, "Open local history").click().run()
    upload(at, "Inspect")
    run_button(at).click().run()
    toggle(at, "Search earlier local runs").set_value(True).run()
    assert any("No earlier saved runs" in i.value for i in at.info)
    assert not (tmp_path / h.FILE).exists()

    def unavailable(*a, **kw):
        raise h.HistoryError("private-path")

    monkeypatch.setattr(h, "recent_before", unavailable)
    at.run()
    assert not _results(at) and any("Your review is unchanged" in w.value for w in at.warning)
    assert all("private-path" not in w.value for w in at.warning)
    assert len(calls) == 2


def test_recent_runs_limit_window_and_threshold_warning(fabricated_inspection_app, tmp_path):
    a, b, c, d = seed(tmp_path)
    item = d.measurements[0]
    for i in range(101):
        h.append(
            tmp_path,
            replace(d, run_id=f"{i:032x}", measurements=(replace(item, score=0, flag=False),)),
        )
    rows, limited = h.recent_before(
        tmp_path, category=d.category, before="2026-01-05T00:00:00.000000+00:00"
    )
    assert limited and len(rows) == 100 and rows[-1].run_id == f"{1:032x}"
    assert h.recent_before(tmp_path, category=d.category, before=d.recorded) == ((c, a), False)
    at, calls = fabricated_inspection_app
    button(at, "Inspection history").click().run()
    upload(at, "Inspect")
    run_button(at).click().run()
    toggle(at, "Search earlier local runs").set_value(True).run()
    assert not at.exception and len(select(at, GAP).options) == 100
    assert any("latest 100" in w.value for w in at.warning)
    assert any("different sides" in w.value for w in at.warning)


def test_review_id_collision_out_of_date_and_corrupt_group(source_app):
    at = _reports(source_app)
    toggle(at, USE).set_value(True).run()
    a, b, c = (reviewed(day) for day in (1, 2, 3))

    def identity(record, hex_string):
        return replace(
            record, evidence=replace(record.evidence, inspection_id="fvi1-" + hex_string)
        )

    a = identity(a, "12345678" + "a" * 24)
    b = identity(b, "12345678" + "b" * 24)
    c = identity(c, "12345679" + "c" * 24)
    at.file_uploader[0].set_value([_file(a), _file(b), _file(c)]).run()
    options = select(at, "Reference review").options
    assert options[0].startswith("12345679 ·") and options[1].startswith(b.evidence.inspection_id)
    assert options[2].startswith(a.evidence.inspection_id)
    at.file_uploader[0].set_value(
        [_file(a), _file(b), ("bad.json", b"private", "application/json")]
    ).run()
    assert not _results(at) and at.error and "private" not in at.error[0].value
    assert not any(b.evidence.inspection_id in t.value for t in at.text)


def test_current_review_with_local_and_file_results_clears_on_new_event(
    fabricated_inspection_app, tmp_path
):
    seed(tmp_path)
    at, calls = fabricated_inspection_app
    enable(at)
    upload(at, "Inspect")
    run_button(at).click().run()
    toggle(at, "Search earlier local runs").set_value(True).run()
    toggle(at, "Compare with review files").set_value(True).run()
    file = next(f for f in at.file_uploader if f.label == "Human Review JSON files")
    file.set_value([_file(reviewed(1))]).run()
    assert len(_results(at)) == 2 and len(calls) == 1
    assert not at.error
    run_button(at).click().run()
    assert not _results(at) and len(at.file_uploader) == 1 and len(calls) == 2
    assert not toggle(at, "Compare with review files").value
    toggle(at, "Search earlier local runs").set_value(True).run()
    assert len(select(at, GAP).options) == 4 and len(calls) == 2


def test_unconfirmed_write_never_compares_the_result_to_itself(
    fabricated_inspection_app, tmp_path, monkeypatch
):
    at, calls = fabricated_inspection_app
    enable(at)
    original = h.append

    def uncertain(root, run):
        original(root, run)
        raise OSError("private")

    monkeypatch.setattr(h, "append", uncertain)
    upload(at, "Inspect")
    run_button(at).click().run()
    assert at.session_state["fv_history_mode"] == "read" and h.browse(tmp_path).count == 1
    toggle(at, "Search earlier local runs").set_value(True).run()
    assert not _results(at) and any("No earlier saved runs" in i.value for i in at.info)
    assert len(calls) == 1
