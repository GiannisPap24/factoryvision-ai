"""Fixed-shift sensitivity and explicit hypothetical comparisons."""

import json
from dataclasses import replace
from decimal import Decimal
from itertools import product

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app

from factoryvision.domain.cost_scenario import (
    Scenario,
    comparison_json,
    sensitivity,
    sensitivity_json,
)

A = Scenario(1000, *map(Decimal, ("2", "10", "1", "50", "2")))


def alternative(miss="5", alarm="2"):
    return A.alternative(miss_percent=Decimal(miss), alarm_percent=Decimal(alarm))


def test_comparison_counts_and_unrounded_amounts():
    b = alternative()
    assert b.missed == 1 and b.false_alarms == Decimal("19.6")
    assert b.missed_eur == 50 and b.alarms_eur == Decimal("39.2")
    assert b.total == Decimal("89.2")
    data = comparison_json(A, b)
    doc = json.loads(data)
    assert doc["schema"] == "hypothetical-shift-v1"
    assert Decimal(doc["B_minus_A_eur"]) == Decimal("-30.40")
    assert doc["max_B_false_alarm_percent_within_A_cost"] == "3.55"
    assert Decimal(doc["A"]["expected_false_alarms"]) == Decimal("9.8")
    assert Decimal(doc["B"]["total_eur"]) == b.total
    assert all(token not in data for token in (b"threshold", b"score", b"history", b"run_id"))
    assert comparison_json(A, b) == data
    assert (
        json.loads(comparison_json(A, alternative("90")))["max_B_false_alarm_percent_within_A_cost"]
        is None
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"volume": 2000},
        {"defect_percent": Decimal(3)},
        {"miss_cost": Decimal(45)},
        {"alarm_cost": Decimal(3)},
    ],
)
def test_mixed_assumptions_rejected(changes):
    with pytest.raises(ValueError, match="must share"):
        comparison_json(A, replace(alternative(), **changes))
    with pytest.raises(ValueError, match="must share"):
        sensitivity(A, replace(alternative(), **changes))


@pytest.mark.parametrize("value", ["-0.01", "100.01", "NaN", "Infinity"])
def test_invalid_rates(value):
    with pytest.raises(ValueError):
        alternative(value)


def test_largest_feasible_rate_is_affordable_and_next_step_is_not():
    # Includes empty good/defective populations, zero costs, equality, both extremes.
    for volume, defects, per_miss, per_alarm, misses, alarms in product(
        (1, 10_000_000),
        ("0", "0.01", "34.57", "100"),
        ("0", "0.01", "1000000"),
        ("0", "0.01", "19.70", "1000000"),
        ("0", "3.45", "10", "100"),
        ("0", "1.01", "100"),
    ):
        a = Scenario(volume, *map(Decimal, (defects, "10", alarms, per_miss, per_alarm)))
        b = a.alternative(miss_percent=Decimal(misses), alarm_percent=Decimal(0))
        cap = b.max_alarm_percent(a.total)
        if cap is None:
            assert b.total > a.total
        else:
            assert 0 <= cap <= 100
            assert cap * 100 == int(cap * 100)
            assert replace(b, alarm_percent=cap).total <= a.total
            if cap < 100:
                assert replace(b, alarm_percent=cap + Decimal("0.01")).total > a.total


def compare(at):
    return next(c for c in at.checkbox if c.label == "Compare with a second scenario")


def put(at, label, value):
    next(n for n in at.number_input if n.label.startswith(label)).set_value(value).run()
    assert not at.exception


def shown(at, phrase):
    assert any(phrase in m.value for m in at.markdown), [m.value for m in at.markdown]


def test_interactive_shift_comparison_is_opt_in_and_session_only(source_app):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    assert not at.get("download_button")
    compare(at).check().run()
    assert not at.exception
    shown(at, "€30.40 lower")
    shown(at, "3.55%")
    assert [d.label for d in at.get("download_button")] == ["Download hypothetical comparison"]
    put(at, "B · Miss", 12.0)
    shown(at, "Misses alone")
    shown(at, "higher")
    put(at, "Cost per false", 0.0)
    shown(at, "Misses alone")
    put(at, "B · Miss", 10.0)
    shown(at, "Equal expected")
    shown(at, "Every false alarm rate")
    put(at, "Items per", 1)
    put(at, "B · Miss", 10.01)
    shown(at, "less than €0.01 higher")
    compare(at).uncheck().run()
    assert not at.get("download_button")
    assert "batch_report" not in at.session_state and "batch_exports" not in at.session_state


@pytest.mark.parametrize("reverse", [True, False])
def test_sensitivity_brackets_actual_centipercent_boundary(reverse):
    a, b = (alternative(), A) if reverse else (A, alternative())
    rows = sensitivity(a, b)
    assert [r.percent for r in rows] == list(map(Decimal, ["0", "0.79", "0.80", "2", "100"]))
    assert (rows[1].delta < 0) == reverse
    assert (rows[2].delta > 0) == reverse
    doc = json.loads(sensitivity_json(a, b))
    assert doc["baseline"] == json.loads(comparison_json(a, b))
    for r, entry in zip(rows, doc["samples"], strict=True):
        assert (
            r.delta
            == replace(b, defect_percent=r.percent).total
            - replace(a, defect_percent=r.percent).total
        )
        assert entry["B_within_A"] == (r.delta <= 0)
        assert Decimal(entry["B_minus_A_eur"]) == r.delta
    assert all(term not in str(doc) for term in ("threshold", "score", "run_id"))


@pytest.mark.parametrize(
    "miss,alarm,phrase",
    [
        (10, 1, "cost the same"),
        (5, 0, "every defective share"),
        (11, 2, "B costs more"),
        (11, 1, "only at 0.00%"),
        (10, 2, "only at 100.00%"),
        (5, 2, "from 0.80% to 100.00%"),
    ],
)
def test_sensitivity_ui_preserves_base_export(source_app, miss, alarm, phrase):
    at, _ = source_app
    at.run().selectbox("workspace_page").set_value("Reports").run()
    compare(at).check().run()
    put(at, "B · Miss", float(miss))
    put(at, "B · False", float(alarm))
    assert len(at.get("download_button")) == 1
    at.toggle("shift_sensitivity").set_value(True).run()
    assert not at.exception
    shown(at, phrase)
    assert len(at.get("download_button")) == 2
    table = next(t.value for t in at.table if "Defective share" in t.value.columns)
    assert list(table["Defective share"]).count("2.00% · current") == 1
    compare(at).uncheck().run()
    assert not at.get("download_button") and "shift_sensitivity" not in at.session_state


def test_exact_equal_boundary_and_duplicate_samples():
    a = Scenario(1000, *map(Decimal, ("50", "10", "0", "1", "1")))
    b = a.alternative(miss_percent=Decimal(0), alarm_percent=Decimal(10))
    assert [r.percent for r in sensitivity(a, b)] == [0, Decimal("49.99"), 50, 100]
    assert [r.percent for r in sensitivity(b, a)] == [0, 50, Decimal("50.01"), 100]
    empty = replace(a, miss_cost=Decimal(0), alarm_cost=Decimal(0), defect_percent=Decimal(0))
    assert [r.percent for r in sensitivity(empty, empty)] == [0, 100]
