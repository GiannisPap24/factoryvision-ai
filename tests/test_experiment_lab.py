"""Independent checks for the generated-only search, split, versions and replay."""

import json
from collections import Counter
from io import BytesIO
from types import SimpleNamespace

import pytest

from factoryvision import readiness
from factoryvision.domain import experiment_lab as shapes
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import experiment_lab as lab
from factoryvision.inference import training_benchmark as benchmark


def _split():
    rows = shapes.examples()
    return tuple([r for r in rows if r["role"] == role] for role in ("development", "validation"))


def test_generated_views_are_unique_paired_and_bound(monkeypatch):
    rows = shapes.examples()
    assert fingerprint(rows) == lab.DATASET
    assert len({(r["width"], r["height"]) for r in rows}) == 120
    assert Counter(r["parent"] for r in rows) == dict.fromkeys(range(1, 61), 2)
    for left, right in zip(rows[::2], rows[1::2], strict=True):
        assert (left["width"], left["height"]) == (right["height"], right["width"])
        assert (left["parent"], left["role"]) == (right["parent"], right["role"])
    dev, val = _split()
    assert len(dev) == 96 and len(val) == 24
    assert not {x["parent"] for x in dev} & {x["parent"] for x in val}
    plan = shapes.recipe("standard", 5)
    with pytest.raises(ValueError):
        shapes.measure(dev, [{**val[0], "parent": 1}], plan, lab.DATASET)
    with pytest.raises(ValueError):
        shapes.select_shapes(val, plan)
    with pytest.raises(ValueError):
        shapes.evaluate(dev, [{"shape": [4, 8]}], 500000)
    with pytest.raises(ValueError):
        shapes.evaluate(val[:1], [{"shape": [4, 8]}], 500000)
    rows[0]["height"] += 1
    monkeypatch.setattr(shapes, "examples", lambda: rows)
    with pytest.raises(ValueError):
        lab.run("all", 5)


def _iou(row, box):
    a, b = row["width"], row["height"]
    w, h = box
    common = min(w, a) * min(h, b)
    return int(1_000_000 * common / (w * h + a * b - common))


@pytest.mark.parametrize("cap", shapes.BUDGETS)
def test_trace_final_metrics_and_single_run_versions(cap):
    dev, val = _split()
    data = lab.run("all", cap)
    assert len(data["runs"]) == 3 and not data["model_loaded"]
    assert not data["training_allowed"] and not data["deployment_allowed"]
    assert not data["independent_evaluation"]
    assert len(json.dumps(data, indent=2).encode()) < lab.LIMIT
    for run in data["runs"]:
        plan = run["recipe"]
        assert lab.run(plan["strategy"], cap)["runs"] == [run]
        assert run["version_sha256"] == fingerprint(
            {k: v for k, v in run.items() if k != "version_sha256"}
        )
        sizes = []
        previous = 0
        for step in run["steps"]:
            assert step["shape"] in plan["pool"] and step["shape"] not in sizes
            sizes.append(step["shape"])
            scores = [max(_iou(row, box) for box in sizes) for row in dev]
            assert previous < step["development_mean_ppm"] == sum(scores) // len(dev)
            assert step["development_matches"] == sum(score >= 500000 for score in scores)
            previous = step["development_mean_ppm"]
        assert 0 < len(sizes) <= cap
        assert run["stop"] == ("budget" if len(sizes) == cap else "plateau")
        for family, observed in run["validation"].items():
            group = [r for r in val if family in ("overall", r["family"])]
            scores = [max(_iou(row, box) for box in sizes) for row in group]
            assert observed == {
                "views": len(group),
                "matches": sum(v >= 500000 for v in scores),
                "mean_ppm": sum(scores) // len(group),
            }


def test_validation_never_selects_shapes_and_versions_bind_recipe():
    dev, val = _split()
    plan = shapes.recipe("expanded", 10)
    original = shapes.measure(dev, val, plan, lab.DATASET)
    alternate = shapes.measure(dev, [{**row, "width": 1} for row in val], plan, "f" * 64)
    assert original["steps"] == alternate["steps"]
    assert original["validation"] != alternate["validation"]
    assert original["version_sha256"] != alternate["version_sha256"]
    assert shapes.overlap(20, 10, [10, 20]) == 333333
    assert shapes.overlap(10, 20, [10, 10]) == 500000
    with pytest.raises(ValueError):
        shapes.recipe("custom", 5)
    for key, budget in (("real", 5), ([], 15), ("standard", True), ("all", 100)):
        with pytest.raises(ValueError):
            lab.run(key, budget)


def test_pause_resume_never_queries_validation_and_rejects_stale_steps(monkeypatch):
    baseline = lab.run("all", 15)
    with monkeypatch.context() as m:
        m.setattr(shapes, "evaluate", lambda *args: pytest.fail("Premature validation"))
        checkpoint = lab.advance("all", 15)
        assert checkpoint["round"] == 1 and not checkpoint["ready"]
        while not checkpoint["ready"]:
            checkpoint = lab.advance("all", 15, checkpoint)
        assert checkpoint["round"] == 13
        assert "validation" not in checkpoint
        with pytest.raises(ValueError):
            lab.advance("all", 15, checkpoint)
    assert lab.run("all", 15, checkpoint=checkpoint) == baseline
    with pytest.raises(ValueError):
        lab.run("standard", 15, checkpoint=checkpoint)
    for bad in [[], {}, {**checkpoint, "round": 14}, {**checkpoint, "ready": 1}]:
        with pytest.raises(ValueError):
            lab.advance("all", 15, bad)
    checkpoint["traces"]["standard"][0]["shape"][0] += 1
    with pytest.raises(ValueError):
        lab.run("all", 15, checkpoint=checkpoint)


def _main(capsys, *args):
    code = readiness.main(["lab", *args])
    return code, json.loads(capsys.readouterr().out)


def test_cli_and_safe_bounded_replay(monkeypatch, capsys):
    code, report = _main(capsys, "--strategy", "all")
    assert code == 0 and report == lab.run("all", 15)
    digest = report["report_sha256"]
    assert digest == "9e3e58f122e2d1bbcbf660f252b3d359b6599e7421ca33b78dec5a47d7dee87d"
    stream = BytesIO(json.dumps(report, indent=2).encode())
    monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=stream))
    code, verified = _main(capsys, "--verify-stdin", digest)
    assert code == 0 and verified["status"] == "REPRODUCED"
    assert not verified["training_allowed"] and not verified["deployment_allowed"]
    assert _main(capsys, "--strategy", "standard", "--budget", "5") == (0, lab.run("standard", 5))
    for options in [
        ("--verify-stdin", digest, "--budget", "5"),
        ("--strategy", "standard", "--strategy", "slender"),
        ("--strategy", "private"),
        ("--strategy", "standard", "--budget", "13"),
        ("--verify-stdin", digest),
    ]:
        code, result = _main(capsys, *options)
        assert code == 2 and result == {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False}
    for payload in [
        b"[]",
        b"{}",
        b'{"a":1,"a":2}',
        b'{"budget":5.0}',
        b" " * (lab.LIMIT + 1),
        b"\xff",
        canonical({**report, "model_loaded": 0}),
        canonical({**report, "extra": "private"}),
        canonical({**report, "budget": 10}),
    ]:
        with pytest.raises(ValueError):
            lab.verify(BytesIO(payload), digest)
    with pytest.raises(ValueError):
        lab.verify(BytesIO(canonical(report)), "wrong")
    report["runs"][0]["steps"][0]["development_matches"] += 1
    report["report_sha256"] = fingerprint({k: v for k, v in report.items() if k != "report_sha256"})
    with pytest.raises(ValueError):
        lab.verify(BytesIO(canonical(report)), report["report_sha256"])


@pytest.mark.parametrize("profile", ["cr7-det", "synthetic-metal"])
def test_generated_epochs_compare_same_rows_across_batch_sizes(profile, monkeypatch, capsys):
    observed = []
    original = benchmark._pass

    def observe(source, rows, size):
        assert all(row["assignment"] == "train" for row in rows)
        digest = original(source, rows, size)
        observed.append((size, [row["id"] for row in rows], digest))
        return digest

    monkeypatch.setattr(benchmark, "_pass", observe)
    code, report = _main(capsys, "--batches", profile)
    assert code == 0 and not report["training_allowed"] and not report["model_loaded"]
    assert report["manifest_sha256"] == benchmark.plan(profile)["recipe"]["manifest_sha256"]
    assert len({tuple(e["row_order"]) for e in report["epochs"]}) == 3
    assert len(observed) == 9
    for epoch in report["epochs"]:
        ids = epoch["row_order"]
        assert sorted(ids) == list(range(1, 9))
        for size, batches in zip((2, 4, 8), epoch["batches"], strict=True):
            assert observed.pop(0) == (size, ids, epoch["ordered_tensor_sha256"])
            assert all(len(chunk) == size for chunk in batches["chunks"])
            assert sum(batches["chunks"], []) == ids
            assert batches["tensor_bytes"] == size * 3 * 256 * 256 * 4
    raw = canonical(report)
    digest = report["report_sha256"]
    monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(raw)))
    code, result = _main(capsys, "--batches", profile, "--verify-stdin", digest)
    assert code == 0 and result["status"] == "REPRODUCED" and len(observed) == 9
    observed.clear()
    with pytest.raises(ValueError):
        lab.verify(BytesIO(raw), digest)
    with pytest.raises(ValueError):
        lab.verify(BytesIO(raw), digest, batches="other")
    assert not observed
    report["epochs"][0]["row_order"].reverse()
    with pytest.raises(ValueError):
        lab.verify(BytesIO(canonical(report)), digest, batches=profile)


@pytest.mark.parametrize("reason", ["late", "unavailable", "mismatch", "runtime"])
def test_incomplete_epochs_never_publish_partial_results(reason, monkeypatch, capsys):
    def fail(*args):
        if reason == "runtime":
            raise RuntimeError("private")
        return "incorrect"

    if reason == "late":
        ticks = iter([0, 1, benchmark.LIMIT_NS])
        monkeypatch.setattr(benchmark, "perf_counter_ns", lambda: next(ticks))
    elif reason == "unavailable":
        monkeypatch.setattr(benchmark.training_cpu, "check", lambda *a: {"status": "UNAVAILABLE"})
    else:
        monkeypatch.setattr(benchmark, "_pass", fail)
    for args in [
        (),
        ("--batches", "cr7-det"),
        ("--batches", "cr7-det", "--budget", "5"),
        ("--strategy", "all", "--verify-stdin", "a" * 64),
    ]:
        assert _main(capsys, *args) == (
            2,
            {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False},
        )
