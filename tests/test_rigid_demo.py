"""A generated third landmark can reject an otherwise plausible alignment."""

import numpy as np
import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_review_app import button

from factoryvision import two_view_demo as demo


@pytest.mark.parametrize("tilt", [-7, -3, 0, 4, 7])
def test_known_rigid_motion_independent_check(tilt):
    expected = (
        "Consistent with part motion",
        "Consistent with a fixed frame position",
        "No single mark to compare",
        "Ambiguous movement",
    )
    for case, label in zip(demo.CASES, expected, strict=True):
        first, second = demo.views(case, 48, tilt=tilt)
        result = demo.assess(first, second)
        assert result.result == label
        assert abs(result.degrees - tilt) < 0.4 and result.check_error < 1.5
        if result.distances:
            assert result.separation > 40
    before, after = demo.views("Moves with part", 0, tilt=7)
    assert demo.compare(before, after)[0] == "Consistent with part motion"


def test_third_pin_is_never_used_to_fit_or_force_a_result():
    base = dict(case="Stays in frame", shift=64, tilt=5)
    valid = demo.assess(*demo.views(**base))
    hidden = demo.assess(*demo.views(**base, check="Hidden"))
    displaced = demo.assess(*demo.views(**base, check="Displaced"))
    assert hidden.result == "Alignment unavailable" and hidden.distances is None
    assert valid.degrees == displaced.degrees and valid.check_error < 2 < displaced.check_error
    assert displaced.result == "Alignment inconclusive" and displaced.distances is None


def test_partial_dots_and_repeated_marks_cannot_silently_change_the_center():
    a, b = demo.views("Moves with part", 0, tilt=7)
    for color, expected in (
        (demo.MARK, "No single mark to compare"),
        (demo.PINS[0], "Alignment unavailable"),
    ):
        y, x = np.nonzero(np.all(b == color, axis=2))
        changed = b.copy()
        changed[y[0], x[0]] = 0
        assert demo.compare(a, changed) == (expected, None)
        repeated = b.copy()
        repeated[y, x + 40] = color
        assert demo.compare(a, repeated) == (expected, None)


def test_midpoint_cannot_be_classified_by_subpixel_rounding():
    for tilt in range(-7, 8):
        for shift in range(12):
            verdict = demo.assess(*demo.views("Partial movement", shift, tilt=tilt))
            assert verdict.result in ("Ambiguous movement", "Alignment inconclusive")
    for settings in (dict(tilt=-8), dict(tilt=7.1), dict(check="unknown")):
        with pytest.raises(ValueError):
            demo.views("Disappears", 30, **settings)


@pytest.mark.parametrize("tilt, shift, drop", [(-6, 3, -3), (-6, 1, -1), (-6, 5, -6)])
def test_diagonal_midpoints_remain_unresolved_even_near_an_endpoint(tilt, shift, drop):
    for case, label in (
        ("Partial movement", "Ambiguous movement"),
        ("Moves with part", "Consistent with part motion"),
        ("Stays in frame", "Consistent with a fixed frame position"),
    ):
        result = demo.assess(*demo.views(case, shift, tilt=tilt, drop=drop))
        assert result.separation > 6 and result.result == label
        if case == "Partial movement":
            assert min(result.distances) <= 3


def test_interactive_rotation_check_and_reset(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    initial = at.session_state["synthetic_demo"]
    at.radio("demo_motion_case").set_value("Moves with part").run()
    at.slider("demo_motion_tilt").set_value(-7).run()
    assert any("Measured rotation -" in cap.value for cap in at.caption)
    for check, status in (
        ("Displaced", "Alignment inconclusive"),
        ("Hidden", "Alignment unavailable"),
        ("In place", "Consistent with part motion"),
    ):
        at.radio("demo_motion_check").set_value(check).run()
        assert not at.exception and any(status in m.value for m in at.markdown)
        assert any("Distance from expected" in c.value for c in at.caption) == (check == "In place")
        assert len(at.get("download_button")) == 4
        assert at.session_state["synthetic_demo"] is initial
    button(at, "Generate synthetic demo").click().run()
    assert (
        "demo_motion_tilt" not in at.session_state and "demo_motion_check" not in at.session_state
    )


@pytest.mark.parametrize("travel", [-8, 8])
@pytest.mark.parametrize("tilt", [-7, 0, 7])
def test_vertical_motion_and_guide_pixels_are_independent(travel, tilt):
    a, b = demo.views("Moves with part", 80, tilt=tilt, drop=travel)
    original = b.copy()
    pose, fit = demo.register(a, b)
    assert fit.check_error <= 2
    result = demo.assess(a, b)
    assert result.result == "Consistent with part motion"
    assert pose.map_point(result.predicted, inverse=True) == pytest.approx((144, 96))
    assert result.original == (144, 96)
    if not tilt:
        assert result.predicted == (224, 96 + travel)
    overlay = demo.guides(b, result)
    assert np.array_equal(b, original) and not np.array_equal(overlay, original)
    assert demo.assess(a, b) == result


def test_unique_mark_required_even_with_valid_alignment():
    a, b = demo.views("Stays in frame", 0, drop=8)
    assert demo.assess(a, b).distances == (8, 0)
    x, y = demo.views("Stays in frame", 0, drop=8, extra=True)
    result = demo.assess(x, y)
    assert result.result == "No single mark to compare"
    with pytest.raises(ValueError):
        demo.guides(y, result)
    for settings in (dict(drop=-9), dict(drop=True), dict(extra=1)):
        with pytest.raises(ValueError):
            demo.views("Moves with part", 0, **settings)


@pytest.mark.parametrize("moving", [True, False])
def test_registration_gives_each_known_item_one_attempt_in_both_grids(moving):
    rows = demo.region_exercise(follows_part=moving)
    assert [r.item for r in rows[:4]] == list("ABCD")
    assert [r.frame for r in rows[:4]] == ([3, 3, 4, 4] if moving else [4] * 4)
    assert [r.aligned for r in rows[:4]] == ([3] * 4 if moving else [4, 4, 3, 3])
    assert all(r.frame is r.aligned is None for r in rows[4:])
    assert [r.exclusion for r in rows[4:]] == [
        "Repeat of item B",
        "Alignment inconclusive",
        "No single mark",
        "Uncertain region",
    ]
    for point in ((128, 40), (130, 45), (8, 62), (255, 138), (-1, 0), (384, 160)):
        assert demo._cell(point) is None
    assert demo._cell((131, 61)) == 1


def test_motion_guides_and_registered_exercise_are_disposable(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Synthetic demo").run()
    button(at, "Generate synthetic demo").click().run()
    initial = at.session_state["synthetic_demo"]
    at.radio("demo_motion_case").set_value("Moves with part").run()
    at.slider("demo_motion_drop").set_value(8).run()
    assert any("Y +8.0 px" in x.value for x in at.caption)
    at.checkbox("demo_motion_guides").uncheck().run()
    assert not any("Cyan square" in x.value for x in at.caption)
    at.checkbox("demo_motion_extra").check().run()
    assert any("Two marks" in x.value for x in at.caption)
    assert "demo_motion_guides" not in at.session_state
    for case in ("Fixed on part", "Fixed in frame"):
        at.radio("demo_region_case").set_value(case).run()
        assert not at.exception
        trace = next(t.value for t in at.table if "Aligned" in t.value.columns)
        coordinates = "plate" if case == "Fixed on part" else "camera"
        assert any(f"**{coordinates} coordinates**" in m.value for m in at.markdown)
        assert len(trace) == 8 and trace["Aligned"][4] == "Repeat of item B"
        assert at.session_state["synthetic_demo"] is initial
        assert len(at.get("download_button")) == 4
    button(at, "Clear synthetic demo").click().run()
    assert not at.exception
    for key in ("demo_motion_extra", "demo_motion_drop", "demo_motion_case", "demo_region_case"):
        assert key not in at.session_state
