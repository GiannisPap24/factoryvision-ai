"""Mean alert demand and whole review slots under a common time budget."""

import json
from dataclasses import replace
from decimal import Decimal
from itertools import product

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_shift_comparison import A, alternative, compare, put, shown

from factoryvision.domain.cost_scenario import (
    ReviewPlan,
    comparison_json,
    review_capacity_json,
)

PLAN = ReviewPlan(1, 15, 30)


def test_lower_error_cost_can_require_more_reviews():
    b = alternative()
    assert b.total < A.total
    a_load, b_load = PLAN.demand(A), PLAN.demand(b)
    assert PLAN.capacity == 30
    assert (a_load.flagged_defects, b_load.flagged_defects) == (18, 19)
    assert (a_load.false_alarms, b_load.false_alarms) == (Decimal("9.8"), Decimal("19.6"))
    assert (a_load.alerts, b_load.alerts) == (Decimal("27.8"), Decimal("38.6"))
    assert (a_load.above_capacity, b_load.above_capacity) == (Decimal("-2.2"), Decimal("8.6"))
    assert (a_load.minutes_each_needed, b_load.minutes_each_needed) == (14, 20)
    assert PLAN.demand(replace(A, alarm_cost=Decimal(0), miss_cost=Decimal(0))) == a_load


def test_no_pooling_of_leftover_seconds_and_no_rounding_away_small_loads():
    plan = ReviewPlan(2, 1, 40)
    assert plan.capacity == 2  # Neither person can fit a second review in the last 20s.
    case = replace(A, volume=2, defect_percent=Decimal(0), alarm_percent=Decimal(100))
    assert plan.demand(case).above_capacity == 0
    assert plan.demand(case).minutes_each_needed == 1
    assert plan.demand(replace(case, volume=3)).minutes_each_needed == 2
    tiny = replace(A, volume=1, defect_percent=Decimal("0.01"))
    tiny = tiny.alternative(miss_percent=Decimal("99.99"), alarm_percent=Decimal(0))
    result = ReviewPlan(3, 0, 61).demand(tiny)
    assert result.above_capacity == Decimal("0.00000001")
    assert result.minutes_each_needed == 2
    assert plan.demand(alternative("100", "0")).minutes_each_needed == 0


def test_whole_minute_boundary_and_exact_demand_across_rates_and_sizes():
    for n, p, miss, alarm, people, seconds in product(
        (1, 1000, 10_000_000),
        (0, 123, 10000),
        (0, 9999, 10000),
        (0, 137, 10000),
        (1, 7, 100),
        (1, 29, 61, 3600),
    ):
        case = replace(
            A,
            volume=n,
            defect_percent=Decimal(p) / 100,
            miss_percent=Decimal(miss) / 100,
            alarm_percent=Decimal(alarm) / 100,
        )
        expected = n * (p * (10000 - miss) + (10000 - p) * alarm)
        demand = ReviewPlan(people, 1440, seconds).demand(case)
        assert demand.alerts * 100_000_000 == expected
        minutes = demand.minutes_each_needed
        assert (minutes * 60 // seconds) * people * 100_000_000 >= expected
        if minutes:
            assert ((minutes - 1) * 60 // seconds) * people * 100_000_000 < expected


@pytest.mark.parametrize(
    "values",
    [
        (0, 1, 1),
        (101, 1, 1),
        (True, 1, 1),
        (1, -1, 1),
        (1, 1441, 1),
        (1, 1.0, 1),
        (1, 1, 0),
        (1, 1, 3601),
        (1, 1, True),
    ],
)
def test_plan_requires_bounded_whole_inputs(values):
    with pytest.raises(ValueError):
        ReviewPlan(*values)


def test_standalone_export_preserves_original_comparison_and_rejects_mixed_shifts():
    b = alternative()
    original = comparison_json(A, b)
    payload = review_capacity_json(A, b, PLAN)
    assert payload == review_capacity_json(A, b, PLAN)
    assert comparison_json(A, b) == original
    result = json.loads(payload)
    assert result["schema"] == "hypothetical-review-capacity-v1"
    assert result["baseline"] == json.loads(original)
    assert result["capacity_per_shift"] == 30
    assert result["A"]["expected_alerts_minus_capacity"] == "-2.2"
    assert result["B"]["expected_alerts"] == "38.6"
    assert result["B"]["minutes_each_needed_for_mean"] == 20
    assert not any(term in payload for term in (b"run_id", b"inspection_id", b"threshold"))
    with pytest.raises(ValueError, match="share"):
        review_capacity_json(A, replace(b, volume=2), PLAN)


def test_review_planner_is_optional_and_resets_with_its_parent(source_app):
    at, engine = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    compare(at).check().run()
    key = "shift_review_capacity"
    assert not at.toggle(key).value
    at.toggle(key).set_value(True).run()
    shown(at, "30 reviews per shift · Only B exceeds capacity.")
    shown(at, "€30.40 lower")
    chart = next(
        x.proto.body
        for x in at.get("html")
        if "fv-review-demand" in x.proto.body and x.proto.body.startswith("<ul")
    )
    assert "A · 27.8 alerts · 2.2 below capacity" in chart
    assert "B · 38.6 alerts · 8.6 above capacity" in chart
    assert "Time needed per reviewer 20 min" in chart
    assert [b.label for b in at.get("download_button")] == [
        "Download hypothetical comparison",
        "Download review capacity JSON",
    ]
    put(at, "Reviewers", 2)
    shown(at, "60 reviews per shift · Both scenarios fit.")
    put(at, "Minutes per reviewer", 0)
    shown(at, "0 reviews per shift · Both scenarios exceed capacity.")
    put(at, "Defective items", 0.0)
    put(at, "B · False alarm", 0.0)
    shown(at, "Only A exceeds capacity.")
    put(at, "False alarm rate", 0.0)
    shown(at, "0 reviews per shift · Both scenarios fit.")
    assert any("0 alerts · at capacity" in e.proto.body for e in at.get("html"))
    compare(at).uncheck().run()
    assert key not in at.session_state and not at.get("download_button")
    compare(at).check().run()
    assert not at.toggle(key).value
    assert not at.exception and not (engine.root / ".factoryvision").exists()
