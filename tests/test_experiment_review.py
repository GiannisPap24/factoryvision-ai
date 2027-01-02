"""One-factor geometry comparisons, source identity and bounded replay."""

import json
from copy import deepcopy
from io import BytesIO
from types import SimpleNamespace

import pytest

from factoryvision import readiness
from factoryvision.domain import experiment_lab as shapes
from factoryvision.domain import experiment_review as metrics
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import experiment_lab as lab
from factoryvision.inference import experiment_review as review


def _book(*keys):
    return {key: lab.run(*key)["report_sha256"] for key in keys}


def _full():
    return review.build({}, complete=True)


def test_matrix_matches_the_original_runs_and_pairs_only_one_factor():
    report = _full()
    assert (
        report["report_sha256"]
        == "f3607cca051f9da2f054c9d9dcfb86d3f5b2565ef7b4e34fd6294b20d5dffd4b"
    )
    assert report["scope"] == "generated_box_geometry_only"
    assert report["development_views"] == 96
    assert report["validation_views"] == 24 and report["validation_parents"] == 12
    assert not any(
        report[k]
        for k in (
            "training_allowed",
            "deployment_allowed",
            "independent_evaluation",
            "model_loaded",
        )
    )
    versions = {v["key"]: v for v in report["versions"]}
    assert len(versions) == 9
    for v in versions.values():
        single = lab.run(v["strategy"], v["limit"])["runs"][0]
        assert single["validation"] == v["validation"]
        assert single["version_sha256"] == v["version_sha256"]
        assert v["development_iou_calls"] == 96 * len(single["recipe"]["pool"])
        assert v["validation_iou_calls"] == 24 * v["used"]
    pairs = report["comparisons"]
    assert len({(p["reference"], p["candidate"]) for p in pairs}) == len(pairs) == 18
    assert sum(p["changed"] == "strategy" for p in pairs) == 9
    for pair in pairs:
        left, right = (versions[pair[k]] for k in ("reference", "candidate"))
        assert [k for k in ("strategy", "limit") if left[k] != right[k]] == [pair["changed"]]
        for family, delta in pair["by_family"].items():
            a, b = left["validation"][family], right["validation"][family]
            assert delta["gained"] - delta["lost"] == b["matches"] - a["matches"]
            assert delta["delta_mean_ppm"] == b["mean_ppm"] - a["mean_ppm"]
    assert pairs[0]["by_family"]["overall"] == {"gained": 8, "lost": 2, "delta_mean_ppm": 180747}
    assert pairs[0]["omit_one_parent_delta_mean_ppm"] == [153650, 200124]
    assert versions["expanded-15"]["stop"] == "plateau"
    assert versions["expanded-15"]["used"] == 12
    assert versions["standard-5"]["validation"]["overall"]["matches"] == 10
    assert versions["expanded-15"]["validation"]["overall"]["matches"] == 24
    assert shapes.examples()[0]["role"] == "development"
    assert b"standard-5 | slender-5 | 8 | 2 | +180747" in review.markdown(report)


def test_partial_history_and_complete_replay_are_atomic_and_deduplicated():
    partial = _book(("standard", 5), ("slender", 15))
    report = review.build(partial)
    assert not report["comparisons"] and b"No pair changes" in review.markdown(report)
    combined = review.build(partial, complete=True)
    assert len(partial) == 2 and len(combined["sources"]) == 5
    assert combined["versions"] == _full()["versions"]
    assert combined["comparisons"] == _full()["comparisons"]
    sources = _book(*[(s, n) for s in lab.CHOICES for n in shapes.BUDGETS])
    all_sources = review.build(sources)
    payload = json.dumps(all_sources, indent=2).encode()
    assert len(payload) < review.LIMIT
    book, actual = review.reproduce(BytesIO(payload), all_sources["report_sha256"])
    assert actual == all_sources and book == sources
    assert len(actual["sources"]) == 12 and len(actual["versions"]) == 9
    for bad in [{}, None, {("standard", True): "a" * 64}, {("all", 5): "a" * 64}]:
        with pytest.raises(ValueError):
            review.build(bad)
    with pytest.raises(ValueError):
        review.build({("all", 15): "a" * 64}, complete=True)


def test_reject_inconsistent_generated_versions_and_validation_totals(monkeypatch):
    runs = lab.run("all", 10)["runs"]
    inconsistent = deepcopy(runs)
    inconsistent[1]["recipe"]["match_ppm"] += 1
    with pytest.raises(ValueError, match="Incompatible"):
        metrics.compare(inconsistent)
    runs[1]["validation"]["overall"]["matches"] += 1
    with pytest.raises(ValueError, match="summary"):
        metrics.compare(runs)
    book = _book(("standard", 5))
    compute = lab.run

    def conflict(selection, budget):
        report = compute(selection, budget)
        if selection == "all":
            report["runs"][0]["stop"] = "changed"
        return report

    monkeypatch.setattr(lab, "run", conflict)
    with pytest.raises(ValueError, match="Conflicting"):
        review.build(book, complete=True)


def test_replay_rejects_rewritten_semantics_even_with_new_digest():
    original = _full()
    for change in (
        lambda r: r.update(training_allowed=True),
        lambda r: r.update(deployment_allowed=True),
        lambda r: r.update(schema=lab.SCHEMA),
        lambda r: r.update(dataset_sha256="b" * 64),
        lambda r: r.update(sources=[]),
        lambda r: r.update(sources=r["sources"] * 5),
        lambda r: r["sources"].append(r["sources"][0]),
        lambda r: r["sources"][0].update(extra="private"),
        lambda r: r["sources"][0].update(report_sha256="1" * 64),
        lambda r: r["sources"][0].update(budget=True),
        lambda r: r["sources"][0].update(selection="other"),
        lambda r: r["versions"].pop(),
        lambda r: r["versions"][0].update(used=True),
        lambda r: r["comparisons"][0]["by_family"]["overall"].update(gained=15),
        lambda r: r["comparisons"][0].update(omit_one_parent_delta_mean_ppm=[0, 0]),
    ):
        changed = deepcopy(original)
        change(changed)
        changed.pop("report_sha256")
        digest = fingerprint(changed)
        raw = canonical({**changed, "report_sha256": digest})
        with pytest.raises(ValueError):
            review.verify(BytesIO(raw), digest)


def _main(capsys, *args):
    code = readiness.main(["lab", "--review", *args])
    return code, json.loads(capsys.readouterr().out)


def test_review_cli_ambiguous_malformed_or_wrong_digest_does_not_dispatch(monkeypatch, capsys):
    code, report = _main(capsys)
    assert code == 0 and report == _full()
    raw = canonical(report)
    key = report["report_sha256"]

    def stream(data):
        monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(data)))

    stream(raw)
    code, check = _main(capsys, "--verify-stdin", key)
    assert code == 0 and check["status"] == "REPRODUCED" and check["versions"] == 9
    monkeypatch.setattr(lab, "run", lambda *a: pytest.fail("Unexpected experiment"))
    for args in [
        ("--budget", "5"),
        ("--review",),
        ("--strategy", "all"),
        ("--batches", "cr7-det"),
        ("--verify-stdin", "private"),
        ("--verify-stdin", key, "--verify-stdin", key),
        ("--verify-stdin", "b" * 64),
    ]:
        stream(raw)
        assert _main(capsys, *args) == (
            2,
            {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False},
        )
    for data in [
        raw + b" " * review.LIMIT,
        b"[]",
        b"\xff",
        b'{"a":1,"a":2}',
        b'{"n":1.0}',
        b"[" * 3000 + b"]" * 3000,
        canonical(lab.SCHEMA),
    ]:
        stream(data)
        assert _main(capsys, "--verify-stdin", key)[0] == 2
