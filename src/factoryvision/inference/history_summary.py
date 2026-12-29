"""Read-only, bounded follow-up across validated runs. No new history fields."""

from dataclasses import dataclass
from statistics import mean

from factoryvision.inference import inspection_history as history


@dataclass(frozen=True, slots=True)
class Workload:
    runs: int
    inputs: int
    results: int
    incomplete: int
    rejected: int
    failed: int
    skipped: int


def workload(runs):
    """Count scored inputs once per run, even if several methods produced results."""
    return Workload(
        len(runs),
        sum(r.inputs for r in runs),
        sum(len(r.measurements) for r in runs),
        sum(bool(r.rejected or r.failed or r.skipped) for r in runs),
        sum(r.rejected for r in runs),
        sum(r.failed for r in runs),
        sum(r.skipped for r in runs),
    )


def compatible(selected, other):
    """Only compare like workflows with the same registered methods and thresholds."""

    def identity(run):
        return {(m.model_id, m.artifact, m.threshold) for m in run.measurements}

    return (
        selected.run_id != other.run_id
        and selected.category == other.category
        and selected.workflow == other.workflow
        and identity(selected) == identity(other)
    )


@dataclass(frozen=True, slots=True)
class MethodSummary:
    count: int
    above: int | None
    mean_ms: float


def _methods(run):
    result = {}
    for model in sorted({m.model_id for m in run.measurements}):
        rows = [m for m in run.measurements if m.model_id == model]
        result[model] = MethodSummary(
            len(rows),
            None if any(m.flag is None for m in rows) else sum(m.flag for m in rows),
            mean(m.inference_ms for m in rows),
        )
    return result


def compare(selected, other):
    if not compatible(selected, other):
        raise history.HistoryError("Choose another run with the same setup.")
    left, right = _methods(selected), _methods(other)
    return {model: (left[model], right[model]) for model in left}
