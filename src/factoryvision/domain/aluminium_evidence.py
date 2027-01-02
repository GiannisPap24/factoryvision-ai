"""5F-A.2 / 5K. Index the published text review, never the underlying samples."""

import json
from typing import NamedTuple

MAX_BYTES = 16 * 1024
_CANDIDATE = "chukyo_texture_with_text_aluminum"
_REVIEW_DATE = "2026-12-30"
_DOSSIER = "docs/reproduction.md#aluminium-plate-scratch-evidence"
_LAB = "https://isl.sist.chukyo-u.ac.jp/archives/texture-with-text_en/"
_SITE = "docs/protocols/metal-scratch-review.md#inspection-setup"
_BUILDER = "docs/dataset-builder.md#before-opening-a-file"


class _Check(NamedTuple):
    owner: str
    source: str
    known: str
    needed: str


# A source supports the recorded observation. It does not settle the open question.
_CHECKS = {
    "release_inventory": _Check(
        "custodian",
        _DOSSIER,
        "The study is listed as DIA 2025 IS3-13. Its date cannot identify a release.",
        "Immutable revision, release date, inventory of the subset and any replacements.",
    ),
    "use_rights": _Check(
        "rights_holder",
        _LAB,
        "The listing mentions a download and requests citation.",
        "Terms for local evaluation, processing, retention, derivatives, publication "
        "and commercial use for this revision and purpose.",
    ),
    "custody": _Check(
        "data_owner",
        _BUILDER,
        "The proposal procedure calls for a rights record and an approved retention period.",
        "Document permitted access, custody, storage, retention period and disposal.",
    ),
    "part_and_face": _Check(
        "quality_lead",
        _SITE,
        "The design uses one face of a flat matte aluminium part.",
        "Representative part, revision, finish, inspected region, acceptable tool mark "
        "and smallest scratch requiring human review.",
    ),
    "acquisition": _Check(
        "acquisition_lead",
        _LAB,
        "The authors describe 1920 x 1080 capture, a 1080 x 1080 crop and 224 x 224 RGB.",
        "Confirm finish, natural or induced defects, lighting, pose, scale, face coverage and "
        "visibility of the agreed mark after cropping and resizing.",
    ),
    "physical_plates": _Check(
        "custodian",
        _LAB,
        "The reported totals count images.",
        "Distinct plate counts by class and a plate-to-view map linking retakes, "
        "neighbouring crops and shared parent frames.",
    ),
    "sessions_and_lots": _Check(
        "custodian",
        _DOSSIER,
        "The example separates material categories for a transfer experiment.",
        "Link physical plates to acquisition sessions, lots and allocations across splits.",
    ),
    "prior_exposure": _Check(
        "study_owner",
        _DOSSIER,
        "The dossier review used public text only.",
        "Complete decision-maker roster and dated declarations covering images, "
        "descriptions, labels and results before each method or threshold decision.",
    ),
    "group_separation": _Check(
        "independent_reviewer",
        _DOSSIER,
        "Past development and observed tests retain their original scope.",
        "Reconcile acquisition groups and derivatives against development, calibration "
        "and historical tests across sources and versions.",
    ),
    "duplicate_review": _Check(
        "independent_reviewer",
        _DOSSIER,
        "Different names or hashes cannot establish independent acquisition.",
        "Separately authorized byte, pixel and near-duplicate audits with each flagged "
        "relationship resolved against provenance.",
    ),
    "label_protocol": _Check(
        "annotation_lead",
        _LAB,
        "The description lists filename and text pairs in GT.csv.",
        "Instructions, label provenance and independent reviewers for the part-level "
        "referral decision. Keep captions separate from image inputs.",
    ),
    "reference_cases": _Check(
        "annotation_lead",
        _DOSSIER,
        "A class or caption cannot establish a referral decision.",
        "Reviewed suspected scratches and negatives, including normal marks, mixed "
        "defects and ambiguous cases. Other defects cannot be assumed scratch-free.",
    ),
    "adjudication": _Check(
        "independent_reviewer",
        _BUILDER,
        "Evaluation proposals require two agreeing reviews.",
        "Independent readings and dated disagreement resolutions. Preserve unable-to-assess "
        "outcomes and exclude unresolved cases from proposals.",
    ),
}


def template():
    """Only private document pointers may vary. The review date is not a release ID."""
    return {
        "schema": "aluminium-evidence-v1",
        "candidate": _CANDIDATE,
        "dossier_date": _REVIEW_DATE,
        "references": dict.fromkeys(_CHECKS),
    }


def _unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError
    return obj


def review(document):
    expected = template()
    if type(document) is not dict or document.keys() != expected.keys():
        raise ValueError
    refs = document["references"]
    if type(refs) is not dict or refs.keys() != _CHECKS.keys():
        raise ValueError
    if any(document[k] != expected[k] for k in ("schema", "candidate", "dossier_date")):
        raise ValueError
    for code in refs.values():
        if code is not None and not (type(code) is int and 1 <= code <= 999_999_999):
            raise ValueError

    return {
        "schema": "aluminium-evidence-report-v1",
        "candidate": _CANDIDATE,
        "collection": "Texture Image Dataset with Text of Defect Aspect",
        "subset": "aluminum",
        "dossier": _DOSSIER,
        "dossier_date": _REVIEW_DATE,
        "release": None,
        "question": "suspected_scratch_for_human_reinspection",
        "unit": "one_physical_plate_at_initial_inspection",
        "declaration_source": _LAB,
        "declared_images": {
            "scratch": 324,
            "normal": 324,
            "discoloration": 324,
            "foreign_object": 324,
        },
        "distinct_plates": None,
        "checks": {
            key: {
                **check._asdict(),
                "reference_supplied": refs[key] is not None,
                "status": "UNVERIFIED",
            }
            for key, check in _CHECKS.items()
        },
        "document_status": "GAPS",
        "eligibility": "NOT CLEARED",
        "scratch_pixel_masks": {
            "status": "UNVERIFIED",
            "source": _DOSSIER,
            "owner": "annotation_lead",
            "needed": "Separate adjudicated scratch masks for any future pixel claim.",
        },
        "references_authenticated": False,
        "independence_verified": False,
        "data_access_granted": False,
        "evaluation_allowed": False,
        "localization_allowed": False,
    }


def read_report(raw):
    """Never include submitted codes, document contents or parser details in a report."""
    try:
        if type(raw) is not bytes or not 0 < len(raw) <= MAX_BYTES:
            raise ValueError
        return review(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (RecursionError, ValueError):
        raise ValueError("Invalid aluminium evidence metadata.") from None
