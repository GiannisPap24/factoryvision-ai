"""Public documentation snapshots cannot close evidence gaps or import images."""

import json
from itertools import permutations

import pytest

from factoryvision import readiness
from factoryvision.domain import aluminium_evidence, dataset_sources


def test_catalogue_distinguishes_publisher_claims_from_evidence():
    review = dataset_sources.report()
    assert review["scope"] == "public_metadata_only"
    assert review["review_date"] == "2027-01-02"
    records = review["sources"]
    assert set(records) == {"fraunhofer", "chukyo", "scratchv2", "kolektor", "nattee"}
    assert json.loads(json.dumps(review)) == review
    for row in records.values():
        assert row["eligibility"] == "NOT CLEARED"
        assert row["release_verified"] is False
        for field in (
            "rights_for_study",
            "physical_group_map",
            "prior_exposure",
            "overlap",
            "independent_labels",
        ):
            assert row[field] == "UNVERIFIED"
        assert all(
            row[field]
            for field in (
                "identifier",
                "access",
                "acquisition",
                "labels",
                "references",
                "next_step",
            )
        )
        for ref in row["references"].values():
            assert ref.startswith(("https://", "docs/")) and ".zip" not in ref

    fr = records["fraunhofer"]
    assert fr["identifier"].startswith("10.24406/fordatis/361")
    assert fr["declared_license"] == "MIT"
    assert fr["reported_plates"] == 18 and fr["reported_images"] is None
    assert "steel" in fr["acquisition"] and "aluminium" in fr["acquisition"]
    assert fr["reported_dimensions"] == [2448, 2050]
    assert "count with scratches is unknown" in fr["labels"]
    chukyo = aluminium_evidence.review(aluminium_evidence.template())
    assert records["chukyo"]["reported_images"] == sum(chukyo["declared_images"].values())
    assert records["chukyo"]["reported_plates"] is None
    assert records["scratchv2"]["reported_images"] == 370
    assert records["scratchv2"]["declared_license"] is None
    assert records["kolektor"]["declared_license"] == "CC BY-NC-SA 4.0"
    assert records["nattee"]["issue"] == "Generic defect label"
    assert set(fr["checks"]) == set(chukyo["checks"])
    for key, check in fr["checks"].items():
        assert check["owner"] == chukyo["checks"][key]["owner"]
        assert check["status"] == "UNVERIFIED" and check["known"] and check["needed"]
        assert set() < set(check["references"]) <= fr["references"].keys()
        assert "reference_supplied" not in check
    assert all("checks" not in row for k, row in records.items() if k != "fraunhofer")
    fr["checks"].clear()
    fr["references"].clear()
    next_review = dataset_sources.report(["fraunhofer"])["sources"]["fraunhofer"]
    assert len(next_review["checks"]) == 13 and len(next_review["references"]) == 3


def test_cli_cannot_promote_a_source_or_mix_a_pair(capsys):
    assert readiness.main(["sources"]) == 0
    assert json.loads(capsys.readouterr().out) == dataset_sources.report()
    for a, b in permutations(dataset_sources.SOURCE_IDS, 2):
        assert readiness.main(["sources", "--source", a, "--source", b]) == 0
        data = json.loads(capsys.readouterr().out)
        assert data == dataset_sources.report([a, b])
        assert set(data["sources"]) == {a, b}
        for field in (
            "data_access_granted",
            "import_allowed",
            "mixing_allowed",
            "training_allowed",
            "evaluation_allowed",
            "deployment_allowed",
        ):
            assert data[field] is False


@pytest.mark.parametrize(
    "selection", [[], "chukyo", [None], [0], [{}], ["other"], ["chukyo", "chukyo"]]
)
def test_bad_keys_are_rejected(selection):
    with pytest.raises(ValueError, match="^Invalid source selection[.]$"):
        dataset_sources.report(selection)


@pytest.mark.parametrize(
    "args",
    [
        ["--source", "private"],
        ["--source", "chukyo", "--source", "chukyo"],
        ["--stdin"],
        ["--template"],
        ["--mix"],
        ["--sou", "chukyo"],
        ["--source"],
    ],
)
def test_cli_never_echoes_bad_input(capsys, args):
    assert readiness.main(["sources", *args]) == 2
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False}
