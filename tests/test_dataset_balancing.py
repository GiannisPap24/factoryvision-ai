"""Closed synthetic sampling. Reference prevalence and connected plates are invariant."""

import json
from dataclasses import replace
from math import fsum, sqrt

import pytest

from factoryvision.domain import balancing as balance
from factoryvision.inference import dataset_balancing as service
from factoryvision.inference.dataset_examples import SAMPLES


def test_known_plate_counts_and_review_holds():
    result = service.report()
    dev = result["development"]
    assert (dev["eligible_plates"], dev["eligible_views"]) == (12, 18)
    assert (dev["held_groups"], dev["held_views"]) == (3, 4)
    assert {row["plates"][0]: row["issues"] for row in dev["held"]} == {
        "P13": ["label_review"],
        "P14": ["label_review"],
        "P15": ["missing_finish"],
    }
    assert not any("probability" in row for row in dev["held"])
    assert result["mapping_version"] == result["rules_version"] == "1.0.0"
    assert result["rare_below_plates"] == 3
    assert {
        key: {r["value"]: r["plates"] for r in dist} for key, dist in dev["distributions"].items()
    } == {
        "defect": {"scratch": 8, "dent": 3, "water_stain": 1},
        "source": {101: 9, 102: 3},
        "finish": {"matte": 8, "brushed": 3, "polished": 1},
        "origin": {"production": 9, "induced": 2, "rendered": 1},
    }
    assert result["calibration"] == {
        "plates": 3,
        "views": 4,
        "defect_counts": {"dent": 2, "scratch": 1},
        "sampling_changed": False,
    }
    assert result["evaluation"] == {
        "plates": 4,
        "views": 7,
        "defect_counts": {"dent": 3, "scratch": 1},
        "sampling_changed": False,
    }
    assert json.loads(json.dumps(result, allow_nan=False)) == result
    for key in (
        "study_admission_allowed",
        "training_allowed",
        "evaluation_allowed",
        "split_assignment_allowed",
        "independence_established",
    ):
        assert result[key] is False


@pytest.mark.parametrize("axis", balance.AXES)
@pytest.mark.parametrize("method", balance.METHODS)
def test_all_marginals_conserve_probability_and_repeats_only_divide_plate_mass(axis, method):
    reference = service.report()
    results = [service.report(axis=axis, method=method, repeats=repeat) for repeat in (False, True)]
    for result in results:
        assert result["calibration"] == reference["calibration"]
        assert result["evaluation"] == reference["evaluation"]
        dev = result["development"]
        assert sum(len(row["views"]) for row in dev["weighted"]) == dev["eligible_views"]
        assert fsum(row["relative_weight"] for row in dev["weighted"]) == pytest.approx(12)
        for row in dev["weighted"]:
            assert row["partition"] == "development" and not row["issues"]
            assert row["probability"] > 0
            assert row["probability"] == pytest.approx(
                row["per_view_probability"] * len(row["views"])
            )
        for key, buckets in dev["distributions"].items():
            assert sum(b["plates"] for b in buckets) == 12
            assert sum(b["views"] for b in buckets) == dev["eligible_views"]
            assert fsum(b["plate_share"] for b in buckets) == pytest.approx(1)
            assert fsum(b["proposed_share"] for b in buckets) == pytest.approx(1)
            for bucket in buckets:
                rows = [r for r in dev["weighted"] if r[key] == bucket["value"]]
                assert bucket["rare"] is (len(rows) < 3)
                assert bucket["plate_share"] == len(rows) / 12
                assert bucket["proposed_share"] == pytest.approx(
                    sum(r["probability"] for r in rows)
                )
                if key == axis:
                    expected = (
                        1 / len(buckets)
                        if method == balance.EQUAL
                        else sqrt(len(rows)) / sum(sqrt(b["plates"]) for b in buckets)
                    )
                    assert bucket["proposed_share"] == pytest.approx(expected)
    before, after = (result["development"] for result in results)
    assert (before["eligible_views"], after["eligible_views"]) == (18, 22)
    assert after["weighted"][1:] == before["weighted"][1:]
    a, b = before["weighted"][0], after["weighted"][0]
    assert len(a["views"]) == 3 and len(b["views"]) == 7
    assert a["relative_weight"] == b["relative_weight"]
    assert a["probability"] == b["probability"]
    assert b["per_view_probability"] == pytest.approx(a["per_view_probability"] * 3 / 7)


def test_reference_drift_does_not_influence_development(monkeypatch):
    before = service.report(axis="origin")
    monkeypatch.setattr(service, "_EVAL", (("E05", 101, "SC", "matte", "production", 33),))
    after = service.report(axis="origin")
    assert before["development"] == after["development"]
    assert before["evaluation"] != after["evaluation"]
    monkeypatch.setattr(service, "_EVAL", (("E05", 101, "OK", "matte", "production", 1),))
    with pytest.raises(ValueError, match="unresolved"):
        service.report()


def test_linked_plates_duplicate_and_cross_partition_rejection():
    a = balance.Observation("a", "A", "X", balance.DEVELOPMENT, 101, "scratch", "matte", "induced")
    b = replace(a, code="b", capture="Y")
    c = replace(b, code="c", plate="B", source=102)
    rows = balance.group_views((a, b, c))[balance.DEVELOPMENT]
    assert rows[0]["issues"] == ["linked_plates", "conflicting_metadata"]
    result = balance.development(rows, "source", "equal")
    assert result["weighted"] == [] and not any(result["distributions"].values())
    for bad in (
        (a, a),
        (replace(a, capture=None),),
        (replace(a, partition="other"),),
        (a, b, replace(c, partition=balance.EVALUATION, defect=None)),
    ):
        with pytest.raises(ValueError):
            balance.group_views(bad)
    for partition in (balance.CALIBRATION, balance.EVALUATION):
        reference = balance.group_views((replace(a, partition=partition),))[partition]
        with pytest.raises(ValueError, match="development"):
            balance.development(reference, "source", "equal")
    with pytest.raises(ValueError, match="Repeated plate"):
        balance.development(rows * 2, "origin", "equal")


def test_bulk_examples_are_unassigned_even_when_the_label_matches():
    data = service.imported(SAMPLES[:6])
    assert (data["selected_views"], data["distinct_plates"]) == (6, 4)
    assert data["weights_available"] is False
    assert data["unassigned"][0]["issues"] == [
        "unassigned",
        "mixed_defects",
        "missing_finish",
        "missing_origin",
    ]
    assert "label_review" in data["unassigned"][1]["issues"]
    single = service.imported(SAMPLES[:1])["unassigned"][0]
    assert single["defect"] == "scratch" and single["partition"] == "unassigned"
    assert single["finish"] is None and single["origin"] is None
    assert "probability" not in json.dumps(data)
    assert all(not data[k] for k in data if k.endswith("_allowed"))
    with pytest.raises(ValueError):
        balance.development([single], "source", "moderate")
    for bad in ((), SAMPLES[:1] * 2, (replace(SAMPLES[0], source=102),), [SAMPLES[0]]):
        with pytest.raises(ValueError):
            service.imported(bad)


@pytest.mark.parametrize("params", [{"axis": "plate"}, {"method": "upsample"}, {"repeats": 1}])
def test_invalid_strategy_cannot_select_a_different_population(params):
    with pytest.raises(ValueError):
        service.report(**params)
