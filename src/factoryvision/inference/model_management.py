"""Compare public 5B records and rehearse a switch with generated metadata only."""

from dataclasses import dataclass, replace
from hashlib import sha256

from factoryvision.inference import inspection_access as access
from factoryvision.inference import model_registry as registry
from factoryvision.inference.model_catalog import CatalogEntry

MATCH = "Exact registry match"
CHANGED = "Same registration, different local availability"
OTHER = "This export belongs to another registered method."
UNKNOWN = "Unknown or changed metadata. Obtain an unchanged registry export."
MAX_BYTES = 64 * 1024


def compare_export(root, records, selected, raw):
    """Match exact public JSON bytes. Never deserialize, echo or trust an upload."""
    access.require(root, "operations", "model-comparison")
    registry.require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
    registry.require(selected in records)
    for record in records:
        catalog = record.catalog
        alternate = CatalogEntry(
            catalog.definition,
            not catalog.available,
            None if catalog.available else record.experiment.artifact_sha256,
        )
        for version, label in ((record, MATCH), (replace(record, catalog=alternate), CHANGED)):
            if registry.json_bytes(version) == raw:
                access.recheck(root)
                return label if record == selected else OTHER
    return UNKNOWN


READY, MISSING, INCOMPATIBLE, STALE, MODEL, DATA, INELIGIBLE, RESTORE = CASES = (
    "Compatible update",
    "Missing model files",
    "Incompatible input format",
    "Stale version",
    "Evidence for a different model",
    "Evidence for a different dataset",
    "Data revision without clearance",
    "Missing rollback files",
)


@dataclass(frozen=True)
class Release:
    generation: int
    model: str
    dataset: str
    input_format: str
    present: bool
    eligible: bool
    evidence_model: str
    evidence_dataset: str


@dataclass(frozen=True)
class Exercise:
    case: str
    current: Release
    target: Release
    blocked: str | None
    switched: bool
    restored: bool


def _fixture(number):
    def identity(field):
        key = f"factoryvision/simulation/{field}/{number}"
        return "practice-" + sha256(key.encode("ascii")).hexdigest()

    model, dataset = identity("model"), identity("data")
    return Release(number, model, dataset, "RGB-128", True, True, model, dataset)


def _problem(current, target, returning):
    if not target.present:
        return "The required files are missing."
    if current.input_format != target.input_format:
        return "The candidate expects a different input format."
    if not returning and target.generation <= current.generation:
        return "The proposed revision is older than the current revision."
    if not target.eligible:
        return "The data revision has no approval for this exercise."
    if target.evidence_model != target.model:
        return "The evidence refers to another model version."
    if target.evidence_dataset != target.dataset:
        return "The evidence refers to another data revision."
    return None


def exercise(case, *, switched=False, restored=False):
    """Rebuild the whole plan from fixed examples. No caller-supplied release is admitted."""
    registry.require(type(case) is str and case in CASES)
    registry.require(type(switched) is type(restored) is bool and not (switched and restored))
    baseline, candidate = _fixture(2), _fixture(3)
    candidate = {
        MISSING: replace(candidate, present=False),
        INCOMPATIBLE: replace(candidate, input_format="GRAY-256"),
        STALE: _fixture(1),
        MODEL: replace(candidate, evidence_model=baseline.model),
        DATA: replace(candidate, evidence_dataset=baseline.dataset),
        INELIGIBLE: replace(candidate, eligible=False),
    }.get(case, candidate)
    problem = _problem(baseline, candidate, False)
    if switched or restored:
        registry.require(problem is None)
        rollback = replace(baseline, present=case != RESTORE)
        rollback_problem = _problem(candidate, rollback, True)
        if switched:
            return Exercise(case, candidate, rollback, rollback_problem, True, False)
        registry.require(rollback_problem is None)
    return Exercise(case, baseline, candidate, problem, False, restored)


def advance(root, plan, *, confirmed):
    """Permit only the next step of an intact, session-only simulation."""
    access.require(root, "operations", "model-rehearsal")
    registry.require(type(plan) is Exercise and confirmed is True)
    expected = exercise(plan.case, switched=plan.switched, restored=plan.restored)
    registry.require(plan == expected and not expected.blocked and not expected.restored)
    result = exercise(plan.case, switched=not plan.switched, restored=plan.switched)
    access.recheck(root)
    return result
