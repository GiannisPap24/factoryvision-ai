"""Paired CPU preprocessing exercises. No model, private inputs or real timings as targets."""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest

from factoryvision import readiness
from factoryvision.domain.training_sources import CR7, SYNTH, fingerprint
from factoryvision.inference import training_benchmark as bench
from factoryvision.inference import training_cpu, training_dataset


def _main(capsys, *extra):
    rc = readiness.main(["benchmark", "--source", CR7, *extra])
    return rc, json.loads(capsys.readouterr().out)


def test_cli_plan_measure_and_check_independently(monkeypatch, capsys):
    rc, plan = _main(capsys)
    assert rc == 0 and set(plan) == {"recipe", "recipe_sha256"}
    recipe = plan["recipe"]
    assert fingerprint(recipe) == plan["recipe_sha256"]
    assert all(not v for k, v in recipe.items() if k.endswith(("_allowed", "_granted")))
    assert recipe["ordered_rows"] == list(range(1, 9)) and not recipe["model_loaded"]
    assert not recipe["gpu_checked"]
    assert len({tuple(r) for r in recipe["rounds"]}) == 6
    assert all(sorted(r) == [2, 4, 8] for r in recipe["rounds"])
    assert plan["recipe_sha256"] != bench.plan(SYNTH)["recipe_sha256"]
    rc, result = _main(capsys, "--run-recipe", plan["recipe_sha256"])
    assert rc == 0 and result["status"] == "MEASURED"
    assert result["recipe"] == recipe
    original = training_cpu.check(CR7, recipe["manifest_sha256"])
    assert result["ordered_tensor_sha256"] == original["batch_sha256"]
    assert len(result["samples_ns"]) == 18
    assert [r["tensor_bytes"] for r in result["summary"]] == [1572864, 3145728, 6291456]
    for r in result["summary"]:
        assert r["min_ns"] <= r["median_ns"] <= r["max_ns"]
        assert r["batch"] * r["chunks"] == 8
    monkeypatch.setattr(bench, "_pass", lambda *a: pytest.fail("Unexpected timed pass"))
    raw = json.dumps(result).encode()
    monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(raw)))
    rc, verified = _main(capsys, "--verify-stdin", result["report_sha256"])
    assert rc == 0 and verified["status"] == "RECORD_MATCHES"
    assert not verified["training_allowed"] and not verified["timings_remeasured"]
    with pytest.raises(ValueError):
        bench.verify(BytesIO(raw), SYNTH, result["report_sha256"])
    with pytest.raises(ValueError):
        bench.verify(BytesIO(raw), CR7, "0" * 64)


def test_rotation_excludes_warmup_and_checks_medians(monkeypatch):
    recipe = bench.plan(SYNTH)
    calls = []

    def record(source, rows, size):
        calls.append(size)
        assert [r["id"] for r in rows] == list(range(1, 9))
        return "a" * 64

    monkeypatch.setattr(bench, "_pass", record)
    monkeypatch.setattr(bench, "_reference", lambda *a: "a" * 64)
    monkeypatch.setattr(
        training_cpu, "check", lambda *a: dict(status="REPRODUCED", batch_sha256="a" * 64)
    )
    ticks = [0]
    for n in range(1, 22):
        ticks.extend((n * 100, n * 100 + n))
    timer = iter(ticks)
    monkeypatch.setattr(bench, "perf_counter_ns", lambda: next(timer))
    result = bench.run(SYNTH, recipe["recipe_sha256"])
    assert calls[:3] == [2, 4, 8]
    assert calls[3:] == [size for order in recipe["recipe"]["rounds"] for size in order]
    assert result["samples_ns"] == list(range(4, 22))
    for row in result["summary"]:
        series = [n for n, s in enumerate(calls, 1) if n > 3 and s == row["batch"]]
        assert row["median_ns"] == (series[2] + series[3]) // 2
        assert row["min_ns"] == min(series) and row["max_ns"] == max(series)


@pytest.mark.parametrize(
    "reason", ["deadline", "late", "mismatch", "unavailable", "exception", "reference"]
)
def test_failed_probes_do_not_publish_any_timings(reason, monkeypatch, capsys):
    plan = bench.plan(CR7)

    def baseline(*a):
        if reason == "exception":
            raise RuntimeError("private")
        return {
            "status": "UNAVAILABLE" if reason == "unavailable" else "REPRODUCED",
            "batch_sha256": "a" * 64,
        }

    ticks = iter([0, bench.LIMIT_NS] if reason == "deadline" else [0, 1, bench.LIMIT_NS])
    if reason in ("deadline", "late"):
        monkeypatch.setattr(bench, "perf_counter_ns", lambda: next(ticks))
    monkeypatch.setattr(training_cpu, "check", baseline)
    monkeypatch.setattr(
        bench, "_reference", lambda *a: ("b" if reason == "reference" else "a") * 64
    )
    chunks = iter(["a" * 64] * 6 + [None])
    monkeypatch.setattr(bench, "_pass", lambda *a: next(chunks))
    rc, result = _main(capsys, "--run-recipe", plan["recipe_sha256"])
    assert rc == 2 and result["status"] == "STOPPED"
    assert result["reason"] == {
        "late": "deadline",
        "exception": "unavailable",
        "reference": "mismatch",
    }.get(reason, reason)
    assert set(result) == {"recipe", "recipe_sha256", "status", "reason"}
    assert "private" not in json.dumps(result)


def test_no_compute_before_matching_recipe(monkeypatch, capsys):
    monkeypatch.setattr(training_cpu, "check", lambda *a: pytest.fail("Unexpected CPU check"))
    plan = bench.plan(CR7)
    for args in (
        ["--run-recipe", "private"],
        ["--verify-stdin", "bad"],
        ["--source", SYNTH],
        ["--run-recipe", plan["recipe_sha256"], "--verify-stdin", "b"],
        ["--run-recipe", bench.plan(SYNTH)["recipe_sha256"]],
    ):
        assert _main(capsys, *args) == (
            2,
            {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False},
        )
    real = training_dataset.reproduce

    def held(*args):
        data = real(*args)
        data["manifest"]["status"] = "HOLD"
        return data

    monkeypatch.setattr(training_dataset, "reproduce", held)
    assert _main(capsys)[0] == 2


@pytest.mark.parametrize(
    "field", ["negative", "bool", "missing", "extra", "digest", "summary", "recipe", "huge"]
)
def test_report_validation_recomputes_even_with_changed_anchor(field):
    prepared, rows = bench._prepare(CR7)
    result = bench._complete(prepared, bench._reference(CR7, rows), list(range(1, 19)))
    result.pop("report_sha256")
    if field == "negative":
        result["samples_ns"][0] = -1
    elif field == "bool":
        result["samples_ns"][0] = True
    elif field == "missing":
        result["samples_ns"].pop()
    elif field == "extra":
        result["filename"] = "private"
    elif field == "digest":
        result["ordered_tensor_sha256"] = "b" * 64
    elif field == "summary":
        result["summary"][0]["median_ns"] = 0
    elif field == "recipe":
        result["recipe"]["training_allowed"] = True
    else:
        result["huge"] = "x" * bench.MAX_REPORT
    anchor = fingerprint(result)
    raw = json.dumps({**result, "report_sha256": anchor}).encode()
    with pytest.raises(ValueError):
        bench.verify(BytesIO(raw), CR7, anchor)


def test_invalid_tensor_is_not_timed(monkeypatch):
    fake = SimpleNamespace(device=SimpleNamespace(type="wrong"))
    monkeypatch.setattr(training_cpu, "tensor", lambda *a: fake)
    assert bench._pass(CR7, [{}], 1) is None
    with pytest.raises(ValueError):
        training_cpu._batch(CR7, [])
