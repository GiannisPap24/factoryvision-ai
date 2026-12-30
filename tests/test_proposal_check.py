"""Only generated 5K proposals under temporary owner custody."""

import io
import json
from datetime import timedelta

import pytest
from test_dataset_builder import issue, row

from factoryvision import maintenance, proposal_check
from factoryvision.inference import dataset_builder as ds


@pytest.fixture
def proposals(tmp_path):
    first = issue(tmp_path, row(), days=90)
    second = issue(tmp_path, row(2), rights=44, prior=first.manifest, days=30)
    return first, second


def test_separate_receipts_and_earliest_retention(proposals):
    a, b = proposals
    first = proposal_check.report(a.manifest, a.version)
    assert first["revision"] == 1 and first["days_until_first_expiry"] == 90
    assert not first["rights_record_changed"]
    report = proposal_check.report(b.manifest, b.version, a.version)
    assert report["status"] == "RECEIPTS_MATCH"
    assert report["records"] == 2 and report["added_records"] == 1
    assert report["days_until_first_expiry"] == 30 and report["revisions_due_first"] == 1
    assert report["rights_record_changed"]
    assert report["unattributed_revisions"] == 2
    assert not any(
        report[k]
        for k in (
            "approval_authenticated",
            "rights_verified",
            "training_allowed",
            "evaluation_allowed",
        )
    )
    for name in ("preview", "approved_by", "images", a.version, b.version):
        assert name not in json.dumps(report)


def test_parent_cannot_be_omitted_or_replaced_and_rollback_detected(proposals):
    a, b = proposals
    for manifest, head, parent in (
        (a.manifest, b.version, a.version),
        (b.manifest, b.version, None),
        (b.manifest, b.version, b.version),
        (a.manifest, a.version, b.version),
    ):
        result = proposal_check.report(manifest, head, parent)
        assert result["status"] == "RECEIPT_MISMATCH"
        assert "records" not in result and "revision" not in result


def test_expired_chain_even_with_matching_receipt(proposals, monkeypatch):
    a, b = proposals
    today = ds._today()
    monkeypatch.setattr(ds, "_today", lambda: today + timedelta(days=29))
    assert proposal_check.report(b.manifest, b.version, a.version)["days_until_first_expiry"] == 1
    monkeypatch.setattr(ds, "_today", lambda: today + timedelta(days=30))
    with pytest.raises(ValueError):
        proposal_check.report(b.manifest, b.version, a.version)


def test_expiry_between_validation_and_report(proposals, monkeypatch):
    a, b = proposals
    today = ds._today()
    timestamps = iter((today, today + timedelta(days=30)))
    monkeypatch.setattr(ds, "_today", lambda: next(timestamps))
    with pytest.raises(ValueError):
        proposal_check.report(b.manifest, b.version, a.version)


def test_invalid_manifest_is_not_a_custody_check(proposals):
    a, _ = proposals
    for bad in (None, a.archive, b"[]", a.manifest.replace(b'"rights":23', b'"rights":45')):
        with pytest.raises(ValueError):
            proposal_check.report(bad, a.version)
    with pytest.raises(ValueError):
        proposal_check.report(a.manifest, "invalid")


@pytest.mark.parametrize("line_end", [b"", b"\n", b"\r\n"])
def test_cli_accepts_exact_version_only(proposals, capsys, monkeypatch, line_end):
    a, b = proposals
    for parent, code in [(a.version, 0), ("f" * 64, 2)]:
        stream = io.TextIOWrapper(io.BytesIO(b.manifest + line_end))
        monkeypatch.setattr(maintenance.sys, "stdin", stream)
        assert maintenance.main(["custody", "--expected", b.version, "--parent", parent]) == code
        result = capsys.readouterr()
        assert a.version not in result.out and not result.err
        assert not json.loads(result.out)["training_allowed"]
