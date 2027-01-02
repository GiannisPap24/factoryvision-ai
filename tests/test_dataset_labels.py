"""Source-specific codes must never turn omission into negative evidence."""

import json
from dataclasses import replace

import pytest

from factoryvision.domain import dataset_sources
from factoryvision.domain import label_harmonization as labels
from factoryvision.inference import dataset_labels as service
from factoryvision.inference.dataset_examples import SAMPLES

SC = ("SC", "Surface scratch")
DT = ("DT", "Dent")
OK = ("OK", "No visible defect")


def test_version_and_source_determine_the_exact_meaning():
    before = dataset_sources.report()
    data = service.report()
    assert data == json.loads(json.dumps(data))
    assert data["mapping_version"] == labels.VERSION == "1.0.0"
    assert data["scope"] == "fictional_labels_only"
    assert data["schema"] == "fv-label-harmonization-v1"
    assert data["summary"] == {
        "views": 12,
        "distinct_parents": 8,
        "label_review_required": 8,
        "categories": {
            "scratch": 2,
            "other_defect": 1,
            "impurity": 1,
            "mixed": 2,
            "unknown": 5,
            "reported_clear": 1,
        },
    }
    assert not any(
        data[key]
        for key in (
            "study_admission_allowed",
            "training_allowed",
            "evaluation_allowed",
            "automatic_disposition_allowed",
        )
    )
    rows = data["rows"]
    assert rows[0]["labels"][0]["original_code"] == rows[3]["labels"][0]["original_code"] == "SC"
    assert [r["category"] for r in rows] == [
        "scratch",
        "other_defect",
        "mixed",
        "impurity",
        "scratch",
        "unknown",
        "reported_clear",
        "unknown",
        "unknown",
        "mixed",
        "unknown",
        "unknown",
    ]
    assert [r["issues"] for r in rows] == [
        [],
        [],
        ["multiple"],
        [],
        [],
        ["ambiguous"],
        ["clear_claim"],
        ["conflict"],
        ["unknown_code"],
        ["multiple"],
        ["missing"],
        ["ambiguous"],
    ]
    assert [label["term"] for row in rows for label in row["labels"]] == [
        "scratch",
        "dent",
        "scratch",
        "water_stain",
        "contamination",
        "scratch",
        None,
        "reported_clear",
        "reported_clear",
        "scratch",
        None,
        "dent",
        "bump",
        "scratch",
        None,
    ]
    for sample, row in zip(SAMPLES, rows, strict=True):
        assert (row["sample"], row["parent"], row["view"]) == (
            sample.code,
            sample.parent,
            sample.view,
        )
        assert row["source"] == sample.source
        assert row["mapping_version"] == data["mapping_version"]
        assert row["source_revision"] == ("A1" if sample.source == 101 else "B1")
        assert row["scratch_negative"] is row["part_decision"] is None
        assert row["label_review_required"] == bool(row["issues"])
        assert "image" not in row and "pixels" not in row and "split" not in row
    assert [r["sample"] for r in rows if r["scratch_evidence"] == "mentioned"] == [
        "FV-01",
        "FV-03",
        "FV-05",
        "FV-08",
        "FV-12",
    ]
    assert all(r["scratch_evidence"] in {"mentioned", "not_established"} for r in rows)
    rows[0]["labels"][0]["original_code"] = "changed"
    assert service.report()["rows"][0]["labels"][0]["original_code"] == "SC"
    assert before == dataset_sources.report() and before["mixing_allowed"] is False


@pytest.mark.parametrize(
    ("source", "revision", "terms", "issues"),
    [
        (102, "B1", (SC,), ["text_mismatch"]),
        (101, "A2", (SC,), ["unknown_vocabulary"]),
        (102, "A1", (SC,), ["unknown_vocabulary"]),
        (103, "A1", (DT,), ["unknown_vocabulary"]),
        (101, "A1", (("sc", "Surface scratch"),), ["unknown_code"]),
        (101, "A1", (("SC", "Surface scratch "),), ["text_mismatch"]),
        (101, "A1", (), ["missing"]),
        (101, "A1", (SC, SC), ["repeated"]),
        (101, "A1", (OK, DT), ["conflict"]),
        (101, "A1", (SC, ("unlisted", "Unknown label")), ["unknown_code"]),
        (101, "A1", (DT, OK, SC, ("X", "Mark")), ["unknown_code", "conflict"]),
    ],
)
def test_unresolved_keeps_the_original_terms_and_order(source, revision, terms, issues):
    row = labels.harmonize(source, revision, terms)
    assert row["category"] == labels.UNKNOWN and row["label_review_required"]
    assert row["issues"] == issues
    assert tuple((r["original_code"], r["original_text"]) for r in row["labels"]) == terms
    assert row["part_decision"] is row["scratch_negative"] is None
    if len(terms) == 1:
        assert row["labels"][0]["term"] is None


@pytest.mark.parametrize(
    "bad",
    [
        (101.0, "A1", (DT,)),
        (101, 1, (DT,)),
        (101, "A1", [DT]),
        (101, "A1", (1,)),
        (101, "A1", (("x", None),)),
    ],
)
def test_reject_malformed_input(bad):
    with pytest.raises(ValueError, match="Invalid source label record"):
        labels.harmonize(*bad)


def test_scope_and_filters_recount_only_shown_views():
    subset = (SAMPLES[7], SAMPLES[0], SAMPLES[6], SAMPLES[3])
    data = service.report(subset, source=101, review_only=True)
    assert [r["sample"] for r in data["rows"]] == ["FV-08", "FV-07"]
    assert data["summary"]["distinct_parents"] == 1
    assert data["summary"]["views"] == data["summary"]["label_review_required"] == 2
    assert sum(data["summary"]["categories"].values()) == 2
    assert service.report(subset, source=102, review_only=True)["rows"] == []
    for source in (None, 101, 102):
        for review in (True, False):
            result = service.report(source=source, review_only=review)
            rows = result["rows"]
            assert rows == [
                r
                for r in service.report()["rows"]
                if (not source or r["source"] == source) and (not review or r["issues"])
            ]
            assert (
                result["summary"]["views"]
                == sum(result["summary"]["categories"].values())
                == len(rows)
            )


def test_invalid_views_and_stale_sources_cannot_substitute_records(monkeypatch):
    first = SAMPLES[0]
    for samples in (
        (),
        [first],
        (1,),
        (first, first),
        (first,) * 13,
        (replace(first, number=True),),
        (replace(first, parent=1003),),
        (replace(first, source=102),),
    ):
        with pytest.raises(ValueError):
            service.report(samples)
    for args in ({"source": 101.0}, {"source": 102}, {"source": "101"}, {"review_only": 1}):
        with pytest.raises(ValueError):
            service.report((first,), **args)
    monkeypatch.setitem(service._SHEET, first.code, (102, "B1", (DT,)))
    with pytest.raises(ValueError, match="Source does not match"):
        service.report()
