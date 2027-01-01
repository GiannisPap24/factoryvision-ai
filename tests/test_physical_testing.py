"""Fabricated worksheet entries only. These tests do not exercise a physical bench."""

import json

import pytest

from factoryvision import physical_testing as pt


def example(trial, *values):
    if trial.needs_scale_review and trial.active:
        trial = trial.confirm_scale(True)
    stage = pt.STAGES[trial.step]
    return trial.advance(
        trial.step, values or tuple(f.example for f in stage.fields), [True] * len(stage.checks)
    )


def through(count, attended=False):
    trial = pt.Trial(attended=attended)
    for _ in range(count):
        trial = example(trial)
    return trial


@pytest.mark.parametrize("step", range(len(pt.STAGES)))
def test_no_missing_or_stale_confirmations(step):
    trial = through(step)
    stage = pt.STAGES[step]
    numbers = [f.example for f in stage.fields]
    checks = [True] * len(stage.checks)
    for invalid in [[], [False] + checks[1:], [1] + checks[1:]]:
        with pytest.raises(ValueError):
            trial.advance(step, numbers, invalid)
    with pytest.raises(ValueError):
        trial.advance(step + 1, numbers, checks)
    with pytest.raises(ValueError):
        trial.advance(step, [*numbers, 0], checks)
    for n, field in enumerate(stage.fields):
        for invalid in (None, True, field.minimum - 1, 10000000, 12.5, "1"):
            with pytest.raises(ValueError):
                trial.advance(step, numbers[:n] + [invalid] + numbers[n + 1 :], checks)


@pytest.mark.parametrize("reason", pt.REASONS)
def test_interruptions_are_distinct_from_terminal_stops(reason):
    before = through(3)
    waiting = before.pause()
    assert json.loads(waiting.encode("owner"))["status"] == "paused"
    with pytest.raises(ValueError):
        waiting.resume(False)
    with pytest.raises(ValueError):
        example(waiting)
    assert example(waiting.resume(True)).data() == through(4).data()
    stopped = waiting.stop(reason)
    assert stopped.stopped == reason and not stopped.active and not stopped.fallback
    assert stopped.acknowledge().fallback
    assert stopped.summary() == before.summary()
    for attempt in (
        stopped.pause,
        lambda: stopped.resume(True),
        lambda: example(stopped),
        lambda: stopped.stop(reason),
    ):
        with pytest.raises(ValueError):
            attempt()
    log = json.loads(stopped.encode("owner"))
    assert log["status"] == "stopped" and log["pauses_before"] == ["lot_a"]
    assert log["remaining_steps"][0] == "lot_a" and log["stop_reason"] == reason


def test_errors_and_spread_stop_without_losing_measurements():
    trial = through(2)
    boundary = example(trial, 10000, 9950, 10010, 10000)
    assert boundary.active and boundary.summary() == {
        "signed_errors_um": [-50, 10, 0],
        "max_abs_error_um": 50,
        "range_um": 60,
    }
    for values in ((10051, 10051, 10051), (9950, 10011, 10000)):
        over = example(trial, 10000, *values)
        assert over.stopped == pt.LIMIT and not over.active
        assert over.rows[-1] == (10000, *values)
        assert json.loads(over.encode("owner"))["status"] == "stopped"
        with pytest.raises(ValueError):
            example(over)
    exact = example(example(example(pt.Trial(), 0, 0, 1)), 10000, 10000, 10000, 10000)
    assert exact.active


def test_distinct_lots_and_consistent_counts():
    first = through(3)
    with pytest.raises(ValueError, match="add up"):
        example(first, 1, 1, 1, 1, 0, 1, 60, 1)
    first = example(first, 1, 1, 1, 0, 0, 3, 61, 1)
    with pytest.raises(ValueError, match="different lot"):
        example(first, 1, 1, 1, 0, 0, 0, 1, 0)
    second = example(first, 2, 1, 0, 1, 0, 0, 60, 2)
    for values in ((3, 0, 0), (2, 3, 0), (1, 0, 3)):
        with pytest.raises(ValueError, match="paired"):
            example(second, *values, 0, 0, 0)
    final = example(example(second, 2, 1, 1, 1, 2, 1))
    result = final.summary()
    assert result["over_budget_lots"] == [1]
    assert result["parts"] == 2 and result["agreeing"] == 1 and result["unassessable"] == 1
    assert result["handling_s"] == 121 and result["waiting_s"] == 3 and result["retakes"] == 3
    assert not final.active
    with pytest.raises(ValueError):
        final.advance(7, [], [])


def test_reports_explicitly_separate_rehearsal_attended_and_partial():
    assert json.loads(pt.Trial().encode("owner"))["status"] == "incomplete"
    for attended in (True, False):
        trial = through(7, attended)
        for role in ("reader", "operator", "administrator", "researcher", "blind", "unknown"):
            with pytest.raises(PermissionError):
                trial.encode(role)
        raw = trial.encode("supervisor")
        if attended:
            with pytest.raises(PermissionError):
                trial.encode("owner")
        else:
            assert raw == trial.encode("owner")
        report = json.loads(raw)
        assert report["mode"] == ("attended_declarations" if attended else "synthetic_rehearsal")
        assert report["status"] == ("awaiting_quality_review" if attended else "rehearsal_complete")
        assert not report["remaining_steps"] and len(report["declarations"]) == 7
        assert "No acceptance" in report["scope"]
        assert report["confirmed_steps"]["review"]["exceptions"] == 0
        assert report["summary"]["parts"] == 20
    with pytest.raises(ValueError):
        pt.Trial().stop("private arbitrary text")


def test_source_precision_is_a_separate_required_check():
    pending = through(3)
    assert pending.needs_scale_review
    with pytest.raises(ValueError):
        pending.advance(3, [field.example for field in pt.STAGES[3].fields], [True, True])
    with pytest.raises(ValueError):
        pending.confirm_scale(False)
    stopped = pending.stop("Another series failed or precision is uncertain")
    assert stopped.rows == pending.rows and not stopped.scale_reviewed
    with pytest.raises(ValueError):
        stopped.confirm_scale(True)
    assert pending.confirm_scale(True).scale_reviewed
