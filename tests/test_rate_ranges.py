"""Bounded hypothetical rate variations with a shared defective population."""

import json
from dataclasses import replace
from decimal import Decimal
from itertools import product

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_shift_comparison import A, alternative, compare, put, shown

from factoryvision.domain.cost_scenario import RateMargins, comparison_json, ranges_json, rate_range

ZERO = RateMargins(*map(Decimal, ("0", "0", "0")))
EXAMPLE = RateMargins(*map(Decimal, ("1", "1", "0.50")))


def test_exact_extrema_with_inputs_and_export():
    b = alternative()
    span = rate_range(A, b, EXAMPLE)
    assert span.minimum.delta == -105 and span.maximum.delta == Decimal("24.60")
    assert span.minimum.a.defect_percent == span.minimum.b.defect_percent == 3
    assert span.maximum.a.defect_percent == span.maximum.b.defect_percent == 1
    assert "Either" in span.conclusion
    payload = ranges_json(A, b, EXAMPLE)
    assert payload == ranges_json(A, b, EXAMPLE)
    doc = json.loads(payload)
    assert doc["baseline"] == json.loads(comparison_json(A, b))
    assert doc["schema"] == "hypothetical-rate-ranges-v1"
    assert doc["plus_minus_percentage_points"] == {"defective": "1", "miss": "1", "alarm": "0.50"}
    for name, pair in (("minimum", span.minimum), ("maximum", span.maximum)):
        assert doc[name + "_B_minus_A"] == json.loads(comparison_json(pair.a, pair.b))
    assert all(term not in payload for term in (b"run_id", b"inspection_id", b"threshold"))


def test_independent_cartesian_arithmetic_including_interior_points():
    for a, b, limits in (
        (A, alternative(), EXAMPLE),
        (A, alternative(), RateMargins(*map(Decimal, ("35", "10", "40")))),
        (A, alternative("100", "100"), RateMargins(*map(Decimal, ("100", "100", "100")))),
        (A, alternative("0.01", "99.99"), ZERO),
    ):

        def levels(v, d):
            return max(0, v - d), v, min(100, v + d)

        deltas = []
        for share, m1, f1, m2, f2 in product(
            levels(a.defect_percent, limits.defective),
            levels(a.miss_percent, limits.miss),
            levels(a.alarm_percent, limits.alarm),
            levels(b.miss_percent, limits.miss),
            levels(b.alarm_percent, limits.alarm),
        ):
            delta = a.volume * (
                share * (m2 - m1) * a.miss_cost + (100 - share) * (f2 - f1) * a.alarm_cost
            )
            deltas.append(delta / Decimal(10000))
        span = rate_range(a, b, limits)
        assert [span.minimum.delta, span.maximum.delta] == [min(deltas), max(deltas)]
        reverse = rate_range(b, a, limits)
        assert reverse.minimum.delta == -span.maximum.delta
        assert reverse.maximum.delta == -span.minimum.delta


def test_sign_equality_clipping_and_shared_shift():
    assert "B costs less" in rate_range(A, alternative(), ZERO).conclusion
    assert "A costs less" in rate_range(alternative(), A, ZERO).conclusion
    assert "same throughout" in rate_range(A, A, ZERO).conclusion
    tie = RateMargins(Decimal(0), Decimal(1), Decimal(0))
    assert "B costs less or ties" in rate_range(A, alternative("8", "1"), tie).conclusion
    assert "A costs less or ties" in rate_range(A, alternative("12", "1"), tie).conclusion
    free = replace(A, miss_cost=Decimal(0), alarm_cost=Decimal(0))
    assert "same throughout" in rate_range(free, free, EXAMPLE).conclusion
    with pytest.raises(ValueError, match="share"):
        rate_range(A, replace(A, volume=A.volume + 1), ZERO)


@pytest.mark.parametrize(
    "value", [Decimal("-1"), Decimal("100.01"), Decimal("NaN"), Decimal("Inf"), 1.0, True]
)
def test_fail_closed_on_invalid_margins(value):
    with pytest.raises(ValueError):
        replace(ZERO, miss=value)


def test_range_is_opt_in_and_resets_without_replacing_baseline(source_app):
    at, engine = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    compare(at).check().run()
    assert not at.toggle("shift_ranges").value
    at.toggle("shift_ranges").set_value(True).run()
    shown(at, "Either scenario")
    shown(at, "€105.00 lower")
    shown(at, "€24.60 higher")
    for label in ("Defective share ±", "Miss rates ±", "False alarm rates ±"):
        put(at, label, 0.0)
    shown(at, "B costs less throughout")
    shown(at, "€30.40 lower")
    assert [b.label for b in at.get("download_button")] == [
        "Download hypothetical comparison",
        "Download rate ranges JSON",
    ]
    compare(at).uncheck().run()
    assert not at.exception and not at.get("download_button")
    assert "shift_ranges" not in at.session_state and not (engine.root / ".factoryvision").exists()
