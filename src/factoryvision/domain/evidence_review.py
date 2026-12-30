"""5F-A metadata triage for one documented candidate. No file or image access."""

import json
from collections import defaultdict

SCHEMA = "cashew-evidence-v1"
RELEASE = "10.5281/zenodo.18785303"
MAX_BYTES = 2 * 1024 * 1024
MAX_LINKS = 12_000
# Each ID refers to separately held evidence. A supplied ID cannot verify a claim.
REFERENCES = {
    "release_inventory": "custodian",
    "use_rights_and_access": "rights_holder",
    "acquisition_mapping": "collection_team",
    "participant_roster": "study_owner",
    "development_and_visa_screen": "independent_reviewer",
    "byte_and_pixel_audit": "independent_reviewer",
    "near_duplicate_review": "independent_reviewer",
    "label_protocol": "annotation_lead",
    "independent_adjudication": "independent_reviewer",
    "defect_pixel_masks": "annotation_lead",
}
GROUPS = ("item", "frame", "recording", "lot")
PARTITIONS = ("development", "calibration", "candidate", "observed_test")


def template():
    return {
        "schema": SCHEMA,
        "release": RELEASE,
        "question": "localization",
        "references": dict.fromkeys(REFERENCES),
        "participants": [],
        "links": [],
    }


def _require(ok):
    if not ok:
        raise ValueError("Invalid evidence metadata.")


def _unique(pairs):
    result = dict(pairs)
    _require(len(result) == len(pairs))
    return result


def _code(value):
    return type(value) is int and 1 <= value <= 999_999_999


def _fields(row, names):
    _require(type(row) is dict and row.keys() == set(names))


def _participants(records):
    _require(type(records) is list and len(records) <= 256)
    known = set()
    unknown = exposed = 0
    for row in records:
        _fields(row, ("actor", "prior_exposure", "declaration"))
        actor, status, code = row["actor"], row["prior_exposure"], row["declaration"]
        _require(_code(actor) and actor not in known)
        _require(code is None or _code(code))
        _require(status in ("unknown", "seen", "none_declared"))
        known.add(actor)
        unknown += status == "unknown" or code is None
        exposed += status == "seen"
    return {"listed": len(known), "unresolved": unknown, "reported_exposure": exposed}


def _links(records):
    _require(type(records) is list and len(records) <= MAX_LINKS)
    partitions = {key: defaultdict(set) for key in GROUPS}
    frame_sources = defaultdict(set)
    pairs = set()
    counts = dict.fromkeys(PARTITIONS, 0)
    incomplete = 0
    for row in records:
        _fields(row, (*GROUPS, "partition"))
        role = row["partition"]
        _require(role in PARTITIONS)
        counts[role] += 1
        incomplete += any(row[k] is None for k in GROUPS)
        for key in GROUPS:
            value = row[key]
            if value is not None:
                _require(_code(value))
                partitions[key][value].add(role)
        # Multiple kernels can appear in the same frame and a kernel may recur.
        if row["frame"] is not None:
            if row["recording"] is not None:
                frame_sources[row["frame"]].add(row["recording"])
            if row["item"] is not None:
                pair = (role, row["frame"], row["item"])
                _require(pair not in pairs)
                pairs.add(pair)
    return {
        "appearances": len(records),
        "by_partition": counts,
        "incomplete": incomplete,
        "conflicting_frame_sources": sum(len(ids) > 1 for ids in frame_sources.values()),
        "shared_between_partitions": {
            name: sum(len(roles) > 1 for roles in index.values())
            for name, index in partitions.items()
        },
    }


def review(document):
    _fields(document, template())
    _require(document["schema"] == SCHEMA and document["release"] == RELEASE)
    _require(document["question"] in ("classification", "localization"))
    refs = document["references"]
    _fields(refs, REFERENCES)
    _require(all(v is None or _code(v) for v in refs.values()))
    missing = {
        key: owner
        for key, owner in REFERENCES.items()
        if refs[key] is None
        and (key != "defect_pixel_masks" or document["question"] == "localization")
    }
    people = _participants(document["participants"])
    links = _links(document["links"])
    problems = []
    if missing:
        problems.append("missing_references")
    if not people["listed"] or people["unresolved"]:
        problems.append("unverified_exposure")
    if people["reported_exposure"]:
        problems.append("prior_exposure")
    if not all(links["by_partition"].values()) or links["incomplete"]:
        problems.append("incomplete_acquisition_groups")
    if links["conflicting_frame_sources"]:
        problems.append("conflicting_frame_sources")
    if any(links["shared_between_partitions"].values()):
        problems.append("group_overlap")
    return {
        "schema": "cashew-evidence-report-v1",
        "release": RELEASE,
        "question": document["question"],
        "document_status": "GAPS" if problems else "INDEPENDENT_REVIEW_REQUIRED",
        "problems": problems,
        "missing_references": missing,
        "participation": people,
        "group_checks": links,
        "references_authenticated": False,
        "independence_verified": False,
        "historical_test": "OBSERVED",
        "data_access_granted": False,
        "evaluation_allowed": False,
    }


def read_report(raw):
    """Only numeric codes and fixed labels. Never echo input, IDs or decoder errors."""
    try:
        _require(type(raw) is bytes and 0 < len(raw) <= MAX_BYTES)
        return review(json.loads(raw.decode("utf-8"), object_pairs_hook=_unique))
    except (RecursionError, ValueError):
        raise ValueError("Invalid evidence metadata.") from None
