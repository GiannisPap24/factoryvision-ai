"""5K.2.7–9. Paired CPU input measurements with no model, weights or file input."""

import hashlib
from itertools import permutations
from time import perf_counter_ns

from factoryvision import station_check
from factoryvision.domain import training_sources as sources
from factoryvision.inference import (
    training_cpu,
    training_dataset,
    training_examples,
    training_intake,
)

SIZES = (2, 4, 8)
SCHEDULE = tuple(permutations(SIZES))
LIMIT_NS = 60 * 10**9
BYTES_PER_VIEW = 3 * 256 * 256 * 4
MAX_REPORT = 32768
EPOCH_SCHEMA = "fv-generated-epochs-v1"


def _require(ok):
    if not ok:
        raise ValueError("Invalid generated comparison.")


def _prepare(source):
    data = training_dataset.reproduce(source, "baseline")
    rows = [row for row in data["manifest"]["rows"] if row["assignment"] == "train"]
    _require(data["manifest"]["status"] == "REVIEW_REQUIRED" and len(rows) == 8)
    recipe = {
        "schema": "fv-input-recipe-v1",
        "scope": "generated_cpu_preprocessing_only",
        "source_profile": source,
        "manifest_sha256": data["manifest_sha256"],
        "ordered_rows": [r["id"] for r in rows],
        "versions": {k: station_check.PROFILE[k] for k in training_cpu.PACKAGES},
        "format": "NCHW-float32-RGB-div255",
        "warmup_order": list(SIZES),
        "rounds": [list(r) for r in SCHEDULE],
        "limit_ns": LIMIT_NS,
        "stop_on": ["deadline", "unavailable", "mismatch"],
        "bytes_per_view": BYTES_PER_VIEW,
        "data_access_granted": False,
        "training_allowed": False,
        "evaluation_allowed": False,
        "gpu_checked": False,
        "model_loaded": False,
        "deployment_allowed": False,
        "5f_b_allowed": False,
    }
    return {"recipe": recipe, "recipe_sha256": sources.fingerprint(recipe)}, rows


def plan(source):
    return _prepare(source)[0]


def _reference(source, rows):
    """Independent byte layout from the same deterministic cards, without torch."""
    import numpy as np

    digest = hashlib.sha256()
    for row in rows:
        rgb = np.asarray(training_examples.render(source, row["id"]), dtype=np.float32)
        digest.update(np.ascontiguousarray(rgb.transpose(2, 0, 1) / np.float32(255)))
    return digest.hexdigest()


def _pass(source, rows, size):
    digest = hashlib.sha256()
    for offset in range(0, len(rows), size):
        chunk = training_cpu.tensor(source, rows[offset : offset + size])
        if (
            chunk.device.type != "cpu"
            or not chunk.is_contiguous()
            or chunk.numel() * chunk.element_size() != size * BYTES_PER_VIEW
        ):
            return None
        digest.update(chunk.numpy())
        del chunk
    return digest.hexdigest()


def rehearse_epochs(source):
    """Run three deterministic data-loader epochs on generated V1 training rows only."""
    try:
        started = perf_counter_ns()
        prepared, rows = _prepare(source)
        manifest = prepared["recipe"]["manifest_sha256"]
        baseline = training_cpu.check(source, manifest)
        _require(baseline["status"] == "REPRODUCED")
        _require(baseline["batch_sha256"] == _reference(source, rows))
        epochs = []
        for epoch in range(1, 4):
            ordered = sorted(rows, key=lambda row: sources.fingerprint([42, epoch, row["id"]]))
            expected = _reference(source, ordered)
            ids = [row["id"] for row in ordered]
            batches = []
            for size in SIZES:
                _require(perf_counter_ns() - started < LIMIT_NS)
                _require(_pass(source, ordered, size) == expected)
                _require(perf_counter_ns() - started < LIMIT_NS)
                batches.append(
                    {
                        "size": size,
                        "chunks": [ids[i : i + size] for i in range(0, len(ids), size)],
                        "tensor_bytes": size * BYTES_PER_VIEW,
                    }
                )
            epochs.append(
                {
                    "epoch": epoch,
                    "row_order": ids,
                    "ordered_tensor_sha256": expected,
                    "batches": batches,
                }
            )
    except (ImportError, RuntimeError, OSError, MemoryError, AttributeError) as exc:
        raise ValueError("Batch rehearsal unavailable.") from exc
    body = {
        "schema": EPOCH_SCHEMA,
        "scope": "generated_input_order_only",
        "source_profile": source,
        "manifest_sha256": manifest,
        "format": prepared["recipe"]["format"],
        "versions": prepared["recipe"]["versions"],
        "order": "ascending_sha256_of_canonical_[seed,epoch,row_id]",
        "seed": 42,
        "limit_ns": LIMIT_NS,
        "epochs": epochs,
        "training_allowed": False,
        "evaluation_allowed": False,
        "model_loaded": False,
        "deployment_allowed": False,
    }
    return {**body, "report_sha256": sources.fingerprint(body)}


def _complete(prepared, digest, times):
    _require(type(times) is list and len(times) == len(SCHEDULE) * len(SIZES))
    _require(all(type(t) is int and 0 < t < LIMIT_NS for t in times) and sum(times) < LIMIT_NS)
    by_size = {s: [] for s in SIZES}
    for size, elapsed in zip((s for order in SCHEDULE for s in order), times, strict=True):
        by_size[size].append(elapsed)
    summary = []
    for size, observed in by_size.items():
        ordered = sorted(observed)
        summary.append(
            {
                "batch": size,
                "chunks": 8 // size,
                "tensor_bytes": size * BYTES_PER_VIEW,
                "median_ns": (ordered[2] + ordered[3]) // 2,
                "min_ns": ordered[0],
                "max_ns": ordered[-1],
            }
        )
    body = {
        **prepared,
        "status": "MEASURED",
        "ordered_tensor_sha256": digest,
        "samples_ns": times,
        "summary": summary,
    }
    return {**body, "report_sha256": sources.fingerprint(body)}


def run(source, expected):
    """Run only the exact built-in recipe. Discard partial timing sets on any stop."""
    prepared, rows = _prepare(source)
    _require(expected == prepared["recipe_sha256"])
    stopped = {**prepared, "status": "STOPPED", "reason": "unavailable"}
    try:
        started = perf_counter_ns()
        baseline = training_cpu.check(source, prepared["recipe"]["manifest_sha256"])
        if baseline["status"] != "REPRODUCED":
            return stopped
        reference = _reference(source, rows)
        if reference != baseline["batch_sha256"]:
            return {**stopped, "reason": "mismatch"}
        times = []
        for number, order in enumerate((SIZES, *SCHEDULE)):
            for size in order:
                start = perf_counter_ns()
                if start - started >= LIMIT_NS:
                    return {**stopped, "reason": "deadline"}
                observed = _pass(source, rows, size)
                finish = perf_counter_ns()
                if finish - started >= LIMIT_NS:
                    return {**stopped, "reason": "deadline"}
                if observed != reference:
                    return {**stopped, "reason": "mismatch"}
                if number:
                    times.append(finish - start)
        return _complete(prepared, reference, times)
    except (ImportError, RuntimeError, ValueError, OSError, MemoryError, AttributeError):
        return stopped


def verify(stream, source, expected):
    """Rebuild the recipe and output digest and recalculate all summaries. No timed rerun."""
    _require(training_intake._digest(expected) and source in sources.RECEIVABLE)
    report = training_intake.read_document(stream, MAX_REPORT)
    _require(type(report) is dict and report.get("report_sha256") == expected)
    prepared, rows = _prepare(source)
    try:
        rebuilt = _complete(prepared, _reference(source, rows), report.get("samples_ns"))
        _require(sources.canonical(report) == sources.canonical(rebuilt))
    except (RecursionError, ImportError, RuntimeError, AttributeError) as exc:
        raise ValueError("Comparison unavailable.") from exc
    return {
        "status": "RECORD_MATCHES",
        "scope": "generated_cpu_preprocessing_only",
        "source_profile": source,
        "timings_remeasured": False,
        "training_allowed": False,
        "deployment_allowed": False,
    }
