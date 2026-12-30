"""5F-A metadata triage and offline CLI boundaries. All identifiers are fictional."""

import io
import json
import sqlite3

import pytest

from factoryvision import readiness
from factoryvision.domain import evidence_review as ev


def document():
    row = ev.template()
    row["references"] = {key: index for index, key in enumerate(ev.REFERENCES, 1)}
    row["participants"] = [{"actor": 50, "prior_exposure": "none_declared", "declaration": 101}]
    row["links"] = [
        {"item": i, "frame": i, "recording": i, "lot": i, "partition": partition}
        for i, partition in enumerate(ev.PARTITIONS, 1)
    ]
    return row


def test_empty_is_not_approval():
    result = ev.review(ev.template())
    assert result["document_status"] == "GAPS"
    assert result["missing_references"] == ev.REFERENCES
    assert "unverified_exposure" in result["problems"]
    assert "incomplete_acquisition_groups" in result["problems"]
    assert result["historical_test"] == "OBSERVED"


def test_repeated_appearances_are_valid_within_one_role_but_never_prove_independence():
    row = document()
    link = row["links"][2]
    row["links"].extend([{**link, "item": 90}, {**link, "frame": 91}])
    result = ev.read_report(json.dumps(row).encode())
    assert result["group_checks"]["by_partition"]["candidate"] == 3
    assert result["document_status"] == "INDEPENDENT_REVIEW_REQUIRED"
    assert not result["problems"]
    for field in (
        "evaluation_allowed",
        "independence_verified",
        "references_authenticated",
        "data_access_granted",
    ):
        assert result[field] is False


def test_candidate_only_leaves_comparisons_unresolved():
    row = document()
    row["links"] = [row["links"][2]]
    result = ev.review(row)
    assert result["group_checks"]["by_partition"] == {
        "development": 0,
        "observed_test": 0,
        "candidate": 1,
        "calibration": 0,
    }
    assert "incomplete_acquisition_groups" in result["problems"]


def test_identical_appearance_in_another_partition_is_a_conflict():
    row = document()
    row["links"].append({**row["links"][2], "partition": "observed_test"})
    result = ev.review(row)
    assert "group_overlap" in result["problems"]
    assert result["group_checks"]["shared_between_partitions"] == dict.fromkeys(ev.GROUPS, 1)


def test_classification_cannot_substitute_for_pixel_mask_review():
    row = document()
    row["references"]["defect_pixel_masks"] = None
    assert ev.review(row)["missing_references"] == {"defect_pixel_masks": "annotation_lead"}
    row["question"] = "classification"
    assert not ev.review(row)["missing_references"]


@pytest.mark.parametrize("role", ("development", "calibration", "observed_test"))
@pytest.mark.parametrize("key", ev.GROUPS)
def test_cross_partition_conflicts(role, key):
    row = document()
    candidate = row["links"][2]
    candidate[key] = next(x[key] for x in row["links"] if x["partition"] == role)
    result = ev.review(row)
    assert result["document_status"] == "GAPS"
    assert "group_overlap" in result["problems"]
    assert result["group_checks"]["shared_between_partitions"][key] == 1
    assert ("conflicting_frame_sources" in result["problems"]) == (key == "frame")


def test_unknown_missing_unattested_and_seen_are_distinct():
    row = document()
    row["links"][2]["frame"] = None
    row["links"][1]["item"] = None
    row["links"][0]["recording"] = None
    row["participants"] += [
        {"actor": 51, "prior_exposure": "unknown", "declaration": 110},
        {"actor": 52, "prior_exposure": "seen", "declaration": 111},
        {"actor": 53, "prior_exposure": "none_declared", "declaration": None},
    ]
    result = ev.review(row)
    assert result["participation"] == {"listed": 4, "unresolved": 2, "reported_exposure": 1}
    assert result["group_checks"]["incomplete"] == 3
    assert set(result["problems"]) == {
        "incomplete_acquisition_groups",
        "unverified_exposure",
        "prior_exposure",
    }


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(release="another"),
        lambda d: d.update(path="private"),
        lambda d: d.update(question="inspection"),
        lambda d: d["references"].update(label_protocol=True),
        lambda d: d["references"].pop("use_rights_and_access"),
        lambda d: d["links"][0].update(item=0),
        lambda d: d["links"][0].update(partition="test"),
        lambda d: d["links"].append(d["links"][0]),
        lambda d: d["participants"].append(d["participants"][0]),
        lambda d: d["participants"][0].update(declaration="private"),
        lambda d: d["participants"][0].update(prior_exposure="verified"),
        lambda d: d.update(links=[None] * (ev.MAX_LINKS + 1)),
    ],
)
def test_bad_input_rejected_without_reflecting_it(change):
    row = document()
    change(row)
    with pytest.raises(ValueError, match="^Invalid evidence metadata[.]$"):
        ev.read_report(json.dumps(row).encode())


@pytest.mark.parametrize(
    "raw",
    [b'{"x":1,"x":1}', b"[" * 5000, b"\xff", b" " * (ev.MAX_BYTES + 1)],
    ids=("duplicate", "deep", "encoding", "oversize"),
)
def test_bad_encoding_and_size(raw):
    with pytest.raises(ValueError):
        ev.read_report(raw)


def invoke(capsys, argv, status=0):
    assert readiness.main(argv) == status
    output = capsys.readouterr()
    assert output.err == "" and "private" not in output.out
    return json.loads(output.out)


def test_cli_template_and_stdin(monkeypatch, capsys):
    assert invoke(capsys, ["evidence", "--template"]) == ev.template()
    assert invoke(capsys, ["evidence"]) == ev.review(ev.template())
    row = document()
    row["participants"][0]["actor"] = 987654321
    stream = io.TextIOWrapper(io.BytesIO(json.dumps(row).encode()))
    monkeypatch.setattr(readiness.sys, "stdin", stream)
    result = invoke(capsys, ["evidence", "--stdin"])
    assert result == ev.review(row)
    assert "987654321" not in json.dumps(result)


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["private"],
        ["evidence", "--stdin", "--template"],
        ["evidence", "--tem"],
        ["station", "--expected", "private"],
        ["integration", "--device", "private"],
    ],
)
def test_invalid_cli_arguments(capsys, argv):
    assert invoke(capsys, argv, 2)["error"] == "CHECK_UNAVAILABLE"


def test_cli_simulator_io_failure(monkeypatch, capsys):
    def fail():
        raise sqlite3.DatabaseError("private")

    monkeypatch.setattr(readiness.integration_drill, "report", fail)
    assert invoke(capsys, ["integration"], 2)["deployment_allowed"] is False
