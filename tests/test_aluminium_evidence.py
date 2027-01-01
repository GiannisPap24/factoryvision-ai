"""5F-A.2 document pointers are fictional. No dataset or image input."""

import io
import json

import pytest

from factoryvision import readiness
from factoryvision.domain import aluminium_evidence as aluminium
from factoryvision.domain import evidence_review as cashew


def invoke(monkeypatch, capsys, args, data=None, expected=0):
    if data is not None:
        stream = io.TextIOWrapper(io.BytesIO(data))
        monkeypatch.setattr(readiness.sys, "stdin", stream)
    assert readiness.main(args) == expected
    captured = capsys.readouterr()
    assert not captured.err
    return json.loads(captured.out)


def test_dossier_and_question_are_fixed(monkeypatch, capsys):
    template = invoke(monkeypatch, capsys, ["aluminium", "--template"])
    result = invoke(monkeypatch, capsys, ["aluminium"])
    assert result == aluminium.read_report(json.dumps(template).encode())
    assert result["schema"] == "aluminium-evidence-report-v1"
    assert result["candidate"] == template["candidate"] == "chukyo_texture_with_text_aluminum"
    assert result["subset"] == "aluminum"
    assert result["dossier_date"] == "2026-12-30" and result["release"] is None
    assert result["question"] == "suspected_scratch_for_human_reinspection"
    assert result["unit"] == "one_physical_plate_at_initial_inspection"
    assert result["declared_images"] == dict.fromkeys(
        ("scratch", "normal", "discoloration", "foreign_object"), 324
    )
    assert result["distinct_plates"] is None
    assert set(result["checks"]) == {
        "release_inventory",
        "use_rights",
        "custody",
        "part_and_face",
        "acquisition",
        "physical_plates",
        "sessions_and_lots",
        "prior_exposure",
        "group_separation",
        "duplicate_review",
        "label_protocol",
        "reference_cases",
        "adjudication",
    }
    assert template["references"] == dict.fromkeys(result["checks"])
    assert not any(row["reference_supplied"] for row in result["checks"].values())
    for row in result["checks"].values():
        assert row["owner"] and row["known"] and row["needed"] and row["source"]
        assert row["status"] == "UNVERIFIED"
    assert result["scratch_pixel_masks"]["status"] == "UNVERIFIED"
    assert result["checks"]["use_rights"]["owner"] == "rights_holder"
    assert result["checks"]["prior_exposure"]["owner"] == "study_owner"
    assert result["checks"]["adjudication"]["owner"] == "independent_reviewer"
    assert result["checks"]["physical_plates"]["source"] == result["declaration_source"]
    assert result["checks"]["part_and_face"]["source"].endswith("#inspection-setup")


@pytest.mark.parametrize("fill", ["none", "one", "all"])
def test_pointers_never_verify_a_gap_or_return_codes(monkeypatch, capsys, fill):
    doc = aluminium.template()
    expected = aluminium.review(aluminium.template())
    for name in doc["references"]:
        if fill == "all" or (fill == "one" and name == "physical_plates"):
            doc["references"][name] = 999_999_999 if name == "physical_plates" else 1
            expected["checks"][name]["reference_supplied"] = True
    result = invoke(monkeypatch, capsys, ["aluminium", "--stdin"], json.dumps(doc).encode())
    assert result == expected and "999999999" not in json.dumps(result)
    assert result["document_status"] == "GAPS" and result["eligibility"] == "NOT CLEARED"
    assert all(row["status"] == "UNVERIFIED" for row in result["checks"].values())
    for flag in (
        "references_authenticated",
        "independence_verified",
        "data_access_granted",
        "evaluation_allowed",
        "localization_allowed",
    ):
        assert result[flag] is False
    assert aluminium.template()["references"]["physical_plates"] is None


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(schema="cashew-evidence-v1"),
        lambda d: d.update(candidate="another"),
        lambda d: d.update(dossier_date="2025-01-01"),
        lambda d: d.update(evaluation_allowed=True),
        lambda d: d.update(references=[]),
        lambda d: d["references"].pop("use_rights"),
        lambda d: d["references"].update(path="private"),
        lambda d: d["references"].update(custody=True),
        lambda d: d["references"].update(custody=0),
        lambda d: d["references"].update(prior_exposure=1_000_000_000),
        lambda d: d["references"].update(prior_exposure=1.5),
        lambda d: d["references"].update(label_protocol="private"),
    ],
)
def test_exact_schema_and_bounded_codes(change):
    row = aluminium.template()
    change(row)
    with pytest.raises(ValueError, match="^Invalid aluminium evidence metadata[.]$"):
        aluminium.read_report(json.dumps(row).encode())


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[]",
        b"\xff",
        b"[" * 5000,
        b'{"private": 2}',
        b"\xef\xbb\xbf" + json.dumps(aluminium.template()).encode(),
        json.dumps(aluminium.template()).replace('"custody":', '"custody": 1, "custody":').encode(),
    ],
    ids=["empty", "array", "encoding", "depth", "unknown", "bom", "duplicate_reference"],
)
def test_bad_input_never_echoed(monkeypatch, capsys, raw):
    assert invoke(monkeypatch, capsys, ["aluminium", "--stdin"], raw, 2) == {
        "error": "CHECK_UNAVAILABLE",
        "deployment_allowed": False,
    }


def test_exact_read_limit_and_cross_register_rejection(monkeypatch, capsys):
    data = json.dumps(aluminium.template()).encode().ljust(aluminium.MAX_BYTES)
    assert aluminium.read_report(data)["document_status"] == "GAPS"
    for command, raw in (
        ("aluminium", data + b" "),
        ("aluminium", json.dumps(cashew.template()).encode()),
        ("evidence", data),
    ):
        result = invoke(monkeypatch, capsys, [command, "--stdin"], raw, 2)
        assert result == {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False}
    assert invoke(monkeypatch, capsys, ["evidence"]) == cashew.review(cashew.template())
    for args in (["--stdin", "--template"], ["--tem"], ["--file", "private"]):
        assert invoke(monkeypatch, capsys, ["aluminium", *args], expected=2) == {
            "error": "CHECK_UNAVAILABLE",
            "deployment_allowed": False,
        }
