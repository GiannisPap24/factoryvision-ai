"""Cross-check every source and purpose without opening or accepting any data."""

import json
from itertools import product

import pytest

from factoryvision import readiness
from factoryvision.app import eligibility_report as sheet
from factoryvision.app import language
from factoryvision.domain import aluminium_evidence, dataset_sources
from factoryvision.domain import dataset_eligibility as evidence


def test_reports_preserve_dossier_evidence_and_scientific_limits(capsys):
    registry = dataset_sources.report()
    chukyo = aluminium_evidence.review(aluminium_evidence.template())
    for source, purpose in product(dataset_sources.SOURCE_IDS, evidence.PURPOSES):
        row = registry["sources"][source]
        report = evidence.report(source, purpose)
        assert readiness.main(["eligibility", "--purpose", purpose, "--source", source]) == 0
        assert json.loads(capsys.readouterr().out) == report
        assert report["source"] == source and report["purpose"] == purpose
        assert report["study"] == evidence.STUDY and report["study_status"] == "PROPOSED"
        assert report["decision"] == "NOT CLEARED" and report["open_checks"] == 14
        assert report["mask_quality"] == "UNVERIFIED" and not report["data_access_granted"]
        assert not report["independence_verified"] and not report["release_verified"]
        assert not any(v for k, v in report.items() if k.endswith("_allowed"))
        assert not report["5f_b_allowed"] and not report["mixing_allowed"]
        assert report["unit"] == registry["unit"] == chukyo["unit"]
        assert report["question"] == registry["question"] == chukyo["question"]
        assert report["identity"]["identifier"] == row["identifier"]
        assert report["identity"]["declared_license"] == row["declared_license"]
        assert report["identity"]["next_step"] == row["next_step"]
        assert set(row["references"].items()) <= report["references"].items()
        checks = report["checks"]
        assert set(checks) == sheet.TITLES.keys()
        assert {c["owner"] for c in checks.values()} == sheet.ROLES.keys()
        assert checks["purpose"]["needed"] == evidence.PURPOSES[purpose][2]
        if purpose == "independent_evaluation":
            assert (
                "two agreeing independent reviews for every candidate view"
                in checks["purpose"]["needed"]
            )
        for name, c in checks.items():
            assert c["known"] and c["needed"] and c["status"] == "UNVERIFIED"
            assert set() < set(c["references"]) <= report["references"].keys()
            if name == "purpose":
                continue
            if source == "fraunhofer":
                assert c == row["checks"][name]
            if source == "chukyo":
                ref = chukyo["checks"][name]
                assert all(c[k] == ref[k] for k in ("owner", "needed", "known", "status"))
                assert [report["references"][k] for k in c["references"]] == [ref["source"]]
        if source in ("fraunhofer", "chukyo"):
            assert report["evidence_depth"] == "source_dossier" and report["dossier_date"]
        else:
            assert report["evidence_depth"] == "registry_screen" and report["dossier_date"] is None
            assert not ({"F1", "C1"} & report["references"].keys())
        assert "reference_supplied" not in json.dumps(report)
        checks.clear()
        assert len(evidence.report(source, purpose)["checks"]) == 14


@pytest.mark.parametrize(
    "argv",
    [
        [],
        ["--source", "chukyo"],
        ["--purpose", "calibration"],
        ["--source", "chukyo", "--purpose", "calibration", "--purpose", "development"],
        ["--source", "nattee", "--source", "fraunhofer", "--purpose", "development"],
        ["--source", "private-name", "--purpose", "development"],
        ["--source", "chukyo", "--purpose", "deploy"],
        ["--source", "nattee", "--purpose", "calibration", "--stdin"],
    ],
)
def test_bad_cli_requests_never_echo_inputs(argv, capsys):
    assert readiness.main(["eligibility", *argv]) == 2
    output = capsys.readouterr()
    assert not output.err
    assert json.loads(output.out) == dict(error="CHECK_UNAVAILABLE", deployment_allowed=False)


def test_wrong_profile_and_incomplete_evidence_fail_closed(monkeypatch):
    for source, purpose in [
        ("fraunhofer", None),
        ("fraunhofer", []),
        (True, "development"),
        ("all", "calibration"),
    ]:
        with pytest.raises(ValueError):
            evidence.report(source, purpose)
    monkeypatch.setattr(evidence, "_evidence", lambda *_: ({}, {}, None))
    with pytest.raises(ValueError, match="Incomplete"):
        evidence.report("fraunhofer", "development")


@pytest.mark.parametrize("greek", [False, True])
def test_localized_report_includes_all_checks_and_references_inside_pages(monkeypatch, greek):
    lines = []
    original = sheet.Canvas.drawString

    def track(pdf, x, y, value):
        end = x + pdf.stringWidth(value)
        assert 32 <= y <= sheet.A4[1] - 32 and 32 <= x <= end <= sheet.A4[0] - 32
        page = pdf.getPageNumber()
        for prior, level, stop, _ in lines:
            if page == prior and y == level:
                assert stop + 3 <= x
        lines.append((page, y, end, value))
        return original(pdf, x, y, value)

    monkeypatch.setattr(sheet.Canvas, "drawString", track)
    tr = language.GREEK.__getitem__ if greek else str
    for source, purpose in product(dataset_sources.SOURCE_IDS, evidence.PURPOSES):
        lines.clear()
        data = sheet.render(source, purpose, greek=greek)
        report = evidence.report(source, purpose)
        assert data.startswith(b"%PDF") and b"/JavaScript" not in data and b"/URI" not in data
        text = [line[-1] for line in lines]
        assert text.count(tr(sheet.DECISION)) == text.count(tr(sheet.LIMITS)) == 5
        assert text.count(tr("All {} checks remain unverified.").format(14)) == 5
        registry_date = tr("Registry review · {}").format(report["registry_date"])
        dossier_date = tr("Dossier review · {}").format(report["dossier_date"])
        assert sum(registry_date in s for s in text) == 5
        assert sum(dossier_date in s for s in text) == (5 if report["dossier_date"] else 0)
        assert (
            sum(tr(evidence.PURPOSES[purpose][0]) in s and evidence.STUDY in s for s in text) == 5
        )
        for n, k in enumerate(report["checks"], 1):
            assert text.count(f"{n:02d}   {tr(sheet.TITLES[k])}") == 1
        for code, reference in report["references"].items():
            assert code in text and reference in text
