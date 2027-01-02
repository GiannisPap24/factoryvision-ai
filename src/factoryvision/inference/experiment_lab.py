"""One generated-only, finite experiment. No real data route, model or persistent store."""

from factoryvision.domain import experiment_lab as shapes
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import training_intake

SCHEMA = "fv-shape-experiment-v1"
DATASET = "d597dd95a4c7cfda2821ba49f06a14a104d9be64ea49965d4f23f51926c6122f"
LIMIT = 64 * 1024
ALL = "all"
CHOICES = (ALL, *shapes.STRATEGIES)


def _prepare(selection, budget):
    if type(selection) is not str or selection not in CHOICES:
        raise ValueError("Invalid experiment.")
    strategies = shapes.STRATEGIES if selection == ALL else (selection,)
    plans = [shapes.recipe(key, budget) for key in strategies]
    rows = shapes.examples()
    if fingerprint(rows) != DATASET:
        raise ValueError("Generated dataset changed.")
    development = [r for r in rows if r["role"] == "development"]
    validation = [r for r in rows if r["role"] == "validation"]
    return plans, development, validation


def _pause(plans, development, number):
    """Rebuild a bounded prefix. No validation row is scored before finishing."""
    budget = plans[0]["max_shapes"]
    if type(number) is not int or not 1 <= number <= budget:
        raise ValueError("Invalid search step.")
    traces = {
        plan["strategy"]: shapes.select_shapes(development, {**plan, "max_shapes": number})
        for plan in plans
    }
    if number > 1 + max(map(len, traces.values())):
        raise ValueError("Search already stopped.")
    body = {
        "dataset_sha256": DATASET,
        "plans": plans,
        "round": number,
        "traces": traces,
        "ready": number == budget or all(len(trace) < number for trace in traces.values()),
    }
    return {**body, "checkpoint_sha256": fingerprint(body)}


def _check(plans, development, checkpoint):
    if type(checkpoint) is not dict:
        raise ValueError("Missing checkpoint.")
    rebuilt = _pause(plans, development, checkpoint.get("round"))
    if canonical(rebuilt) != canonical(checkpoint):
        raise ValueError("Checkpoint changed.")


def advance(selection, budget, checkpoint=None):
    plans, development, _ = _prepare(selection, budget)
    if checkpoint is None:
        return _pause(plans, development, 1)
    _check(plans, development, checkpoint)
    if checkpoint["ready"]:
        raise ValueError("Search already stopped.")
    return _pause(plans, development, checkpoint["round"] + 1)


def run(selection, budget, *, checkpoint=None):
    plans, development, validation = _prepare(selection, budget)
    if checkpoint is not None:
        _check(plans, development, checkpoint)
    runs = [shapes.measure(development, validation, plan, DATASET) for plan in plans]
    body = {
        "schema": SCHEMA,
        "scope": "generated_box_geometry_only",
        "selection": selection,
        "budget": budget,
        "dataset_sha256": DATASET,
        "development_views": len(development),
        "validation_views": len(validation),
        "parents": len({r["parent"] for r in development + validation}),
        "runs": runs,
        "training_allowed": False,
        "deployment_allowed": False,
        "independent_evaluation": False,
        "model_loaded": False,
    }
    return {**body, "report_sha256": fingerprint(body)}


def verify(stream, expected, *, batches=None):
    """Only an explicit external profile can request a CPU rehearsal."""
    if not training_intake._digest(expected):
        raise ValueError("Expected a separate report digest.")
    report = training_intake.read_document(stream, LIMIT)
    if type(report) is not dict or report.get("report_sha256") != expected:
        raise ValueError("Unexpected report.")
    if batches is not None:
        from factoryvision.inference import training_benchmark

        if (
            report.get("source_profile") != batches
            or report.get("schema") != training_benchmark.EPOCH_SCHEMA
        ):
            raise ValueError("Batch profile mismatch.")
        rebuilt = training_benchmark.rehearse_epochs(batches)
    else:
        rebuilt = run(report.get("selection"), report.get("budget"))
    if canonical(rebuilt) != canonical(report):
        raise ValueError("Experiment could not be reproduced.")
    return {
        "status": "REPRODUCED",
        "report_sha256": expected,
        "scope": rebuilt["scope"],
        "training_allowed": False,
        "deployment_allowed": False,
    }
