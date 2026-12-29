"""Only generated patterns may enter the disposable similarity exercise."""

from dataclasses import replace
from fractions import Fraction

import numpy as np
import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_review_app import button, save

from factoryvision import pattern_demo as demo
from factoryvision.inference import inspection_history, review


@pytest.mark.parametrize("pattern", demo.PATTERNS[:-1])
def test_pattern_ranking_uses_disjoint_items_and_one_eligible_view_per_item(pattern):
    aligned = demo.search(pattern)
    assert aligned.matches[0].example.pattern == pattern
    assert {m.example.item for m in aligned.matches} == set("ABCD")
    assert len(aligned.matches) == 4
    assert all(m.example.setup == aligned.query.setup for m in aligned.matches)
    assert {e.view: why for e, why in aligned.exclusions} == {
        "A2": "Repeat of A1",
        "Q2": "Same item as query",
        "V1": "Different setup version",
        "X1": "Copy of query mask",
        "N1": "No mark",
    }
    assert all(m.example.mask != aligned.query.mask for m in aligned.matches)


def test_empty_query_does_not_rank_a_blank_reference_as_a_perfect_match():
    result = demo.search("No mark")
    assert not result.matches and not result.exclusions
    for settings in (
        dict(offset=9),
        dict(offset=-9),
        dict(offset=1.5),
        dict(offset=False),
        dict(align=1),
    ):
        with pytest.raises(ValueError):
            demo.search("Open ring", **settings)
    with pytest.raises(ValueError):
        demo.search("unknown")
    with pytest.raises(ValueError):
        demo.search(b"pixels")


def test_offset_search_never_uses_pattern_names_or_implies_ground_truth():
    displaced = demo.search("Spot cluster", offset=-8)
    top = displaced.matches[0]
    assert top.example.pattern == "Parallel lines" and top.dx == -demo.RADIUS
    other = replace(top.example, pattern="Unknown", item="K")
    hit = demo._match(displaced.query.pixels(), other, True)
    assert replace(hit, example=top.example) == top


def test_edges_do_not_wrap_and_displaced_pixels_still_count_in_union():
    query = np.zeros(demo.SIZE[::-1], dtype=bool)
    query[0, 0] = query[1, 0] = True
    reference = np.zeros(query.shape, dtype=np.uint8)
    reference[0, -1] = reference[1, 0] = reference[2, 0] = True
    hit = demo._match(query, demo.Example("E1", "E", "Edge", reference.tobytes()), True)
    assert (hit.dx, hit.dy, hit.shared, hit.union) == (0, -1, 2, 3)
    assert hit.initial_overlap == Fraction(1, 4) and hit.overlap == Fraction(2, 3)
    reference[:, 0] = 0
    none = demo._match(query, replace(hit.example, mask=reference.tobytes()), True)
    assert (none.dx, none.dy, none.shared) == (0, 0, 0)


def test_equal_overlap_orders_views_by_id_and_shifts_by_least_travel(monkeypatch):
    mask = demo._mark("Parallel lines", 2, 3, variant=True)
    a = demo.Example("E1", "E", "First", mask)
    b = demo.Example("F1", "F", "Second", demo._mark("Parallel lines", -2, 3, variant=True))
    monkeypatch.setattr(demo, "_examples", lambda _: (b, a))
    first, second = demo.search("Parallel lines").matches
    assert first.overlap == second.overlap
    assert first.example.view == "E1" and second.example.view == "F1"
    assert (first.dx, first.dy) == (0, -3)


@pytest.mark.parametrize("pattern", demo.PATTERNS[:-1])
def test_all_offsets_are_ordered_and_overlay_counts_are_exact(pattern):
    for offset in range(-8, 9):
        fixed = demo.search(pattern, offset=offset, align=False)
        moving = demo.search(pattern, offset=offset)
        assert [m.overlap for m in moving.matches] == sorted(
            (m.overlap for m in moving.matches), reverse=True
        )
        for hit in moving.matches:
            initial = next(m for m in fixed.matches if m.example == hit.example)
            assert initial.dx == initial.dy == 0
            assert hit.overlap >= hit.initial_overlap == initial.overlap
            assert max(abs(hit.dx), abs(hit.dy)) <= demo.RADIUS
        best = moving.matches[0]
        left, right, overlay = demo.diagram(moving.query, best)
        pixels = np.asarray(overlay)[::4, ::4]
        white = np.all(pixels == 255, axis=2)
        assert white.sum() == best.shared
        assert np.count_nonzero(pixels[:, :, 0] >= 45) == best.union
        assert left.size == right.size == overlay.size == (384, 256)


def opened(source_app):
    at, engine = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    assert at.radio("demo_memory_pattern").value is None and len(at.image) == 8
    return at, engine


def choose(at, pattern):
    at.radio("demo_memory_pattern").set_value(pattern).run()
    assert not at.exception


def selector(at):
    return next(s for s in at.selectbox if s.label == "Compare a ranked example")


def test_flags_filter_and_clear_without_altering_any_review_or_export(source_app):
    at, engine = opened(source_app)
    saved = save(at, "demo", note="Private practice note")
    exported = review.json_bytes(saved.records)
    original = at.session_state["synthetic_demo"]
    choose(at, "Open ring")
    assert len(at.image) == 11 and selector(at).value.startswith("C1 · Open ring · 92.5%")
    (trace,) = [
        x.value for x in at.table if "Setup" in x.value.columns and "View" in x.value.columns
    ]
    assert len(trace) == 9 and list(trace["Status"]).count("Eligible") == 4
    assert "Private practice note" not in str(trace)
    button(at, "Flag C1 for follow-up").click().run()
    choice = next(v for v in selector(at).options if v.startswith("A1 ·"))
    selector(at).set_value(choice).run()
    button(at, "Flag A1 for follow-up").click().run()
    at.toggle("demo_memory_only").set_value(True).run()
    assert [s[:2] for s in selector(at).options] == ["C1", "A1"]
    choose(at, "Parallel lines")
    assert len(selector(at).options) == 2
    assert any("before filtering" in c.value and "Rank 1 of" not in c.value for c in at.caption)
    for _ in range(2):
        view = selector(at).value[:2]
        button(at, f"Remove flag from {view}").click().run()
        assert not at.exception
    assert len(at.image) == 8 and any("No flagged examples" in x.value for x in at.info)
    at.toggle("demo_memory_only").set_value(False).run()
    assert len(selector(at).options) == 4
    assert at.session_state["synthetic_demo"] is original
    assert at.session_state["fv_review_demo_bundle"] is saved
    assert review.json_bytes(saved.records) == exported
    assert len(at.get("download_button")) == 4
    assert at.session_state["fv_activity"].review_saves == 0
    assert not (engine.root / inspection_history.FILE).exists()
    assert not at.camera_input and not at.file_uploader


def test_shift_limit_and_empty_query_never_show_a_stale_match(source_app):
    at, _ = opened(source_app)
    choose(at, "Spot cluster")
    button(at, "Flag B1 for follow-up").click().run()
    at.slider("demo_memory_offset").set_value(-8).run()
    assert selector(at).value.startswith("D1 ·")
    assert any("different generated shape" in w.value for w in at.warning)
    assert any("search limit" in w.value for w in at.warning)
    at.toggle("demo_memory_align").set_value(False).run()
    assert any("Example shift X +0 px, Y +0 px" in c.value for c in at.caption)
    assert not any("search limit" in w.value for w in at.warning)
    choose(at, "No mark")
    assert len(at.image) == 8 and any("No examples were ranked" in i.value for i in at.info)
    assert not any(s.label == "Compare a ranked example" for s in at.selectbox)
    choose(at, "Diagonal trace")
    assert at.session_state["demo_memory_flags"] == ("B1",)


@pytest.mark.parametrize("transition", ["regenerate", "clear", "category", "workspace"])
def test_memory_session_lifetime(source_app, transition):
    at, _ = opened(source_app)
    choose(at, "Open ring")
    button(at, "Flag C1 for follow-up").click().run()
    at.toggle("demo_memory_only").set_value(True).run()
    if transition == "category":
        at.selectbox[0].set_value("MetalParts (experimental)").run()
    elif transition == "workspace":
        at.selectbox("workspace_page").set_value("Image inspection").run()
        assert button(at, "Run inspection").disabled
    else:
        label = "Generate synthetic demo" if transition == "regenerate" else "Clear synthetic demo"
        button(at, label).click().run()
    assert not at.exception and "demo_memory_flags" not in at.session_state
    assert "demo_memory_only" not in at.session_state
    if transition == "regenerate":
        assert at.radio("demo_memory_pattern").value is None
