"""Offline 5K.1.10 evidence for the proposed aluminium scratch study, never an admission."""

from factoryvision.domain import aluminium_evidence, dataset_sources

STUDY = "FactoryVision Multi-Source Dataset V1"
PROTOCOL = "docs/protocols/metal-scratch-review.md#what-to-decide-first"
GUIDE = "docs/dataset-builder.md#scientific-eligibility-report"
PURPOSES = {
    "development": (
        "Development",
        "study_owner",
        "Document development use and keep all related plates and variants out of calibration "
        "and independent evaluation.",
    ),
    "calibration": (
        "Calibration",
        "study_owner",
        "Reserve unseen physical groups before choosing a threshold. Record the selection rule "
        "and exclude these groups from independent evaluation.",
    ),
    "independent_evaluation": (
        "Independent evaluation",
        "independent_reviewer",
        "Freeze the method and threshold first. Require separately acquired groups, dated "
        "exposure declarations and two agreeing independent reviews for every candidate view.",
    ),
}

# A registry summary is less specific than a reviewed dossier. These requirements refer
# to the study protocol and never borrow another collection's evidence or citations.
_SCREEN = {
    "release_inventory": ("custodian", "access", "Identify the exact release and file inventory."),
    "use_rights": (
        "rights_holder",
        "access",
        "Verify terms for this release, purpose and derivatives.",
    ),
    "custody": ("data_owner", None, "Document access, retention and deletion for every copy."),
    "part_and_face": (
        "quality_lead",
        "acquisition",
        "Confirm finish, inspected face and permitted tool marks.",
    ),
    "acquisition": (
        "acquisition_lead",
        "acquisition",
        "Document scale, lighting and visibility after preprocessing.",
    ),
    "physical_plates": (
        "custodian",
        "acquisition",
        "Map each view, face and crop to its physical plate.",
    ),
    "sessions_and_lots": (
        "custodian",
        None,
        "Link repeated views, variants and sessions to production lots.",
    ),
    "prior_exposure": (
        "study_owner",
        None,
        "Collect dated exposure declarations from all decision makers.",
    ),
    "group_separation": (
        "independent_reviewer",
        None,
        "Check groups against development, calibration and historical tests.",
    ),
    "duplicate_review": (
        "independent_reviewer",
        None,
        "Require a separately authorized cross-source duplicate review.",
    ),
    "label_protocol": (
        "annotation_lead",
        "labels",
        "Verify scratch-specific instructions and label provenance.",
    ),
    "reference_cases": (
        "annotation_lead",
        "labels",
        "Review scratches, negatives, mixed defects and uncertain cases by plate.",
    ),
    "adjudication": (
        "independent_reviewer",
        None,
        "Document independent readings and resolution of disagreements.",
    ),
}


def _evidence(key, source):
    references = source["references"].copy()
    if key == "fraunhofer":
        return source["checks"], references, dataset_sources.REVIEW_DATE
    if key == "chukyo":
        dossier = aluminium_evidence.review(aluminium_evidence.template())
        checks = {}
        for name, row in dossier["checks"].items():
            ref = row["source"]
            if ref not in references.values():
                references[f"C{len(references) + 1}"] = ref
            code = next(k for k, v in references.items() if v == ref)
            checks[name] = {k: row[k] for k in ("owner", "status", "known", "needed")}
            checks[name]["references"] = [code]
        return checks, references, dossier["dossier_date"]
    checks = {
        name: dict(
            owner=owner,
            status="UNVERIFIED",
            known=source[field] if field else "No supporting record in this review.",
            needed=needed,
            references=list(source["references"]) if field else ["P", "G"],
        )
        for name, (owner, field, needed) in _SCREEN.items()
    }
    return checks, references, None


def report(source, purpose):
    """Build from fixed public records only. A matching software receipt cannot close a gap."""
    if type(purpose) is not str or purpose not in PURPOSES:
        raise ValueError("Invalid study purpose.")
    registry = dataset_sources.report([source])
    item = registry["sources"][source]
    checks, refs, dossier_date = _evidence(source, item)
    refs["G"] = GUIDE
    refs["P"] = PROTOCOL
    _, owner, requirement = PURPOSES[purpose]
    checks["purpose"] = dict(
        owner=owner,
        status="UNVERIFIED",
        references=["P", "G"],
        known="No approved assignment for this purpose.",
        needed=requirement,
    )
    if set(checks) != {*_SCREEN, "purpose"} or any(
        c["status"] != "UNVERIFIED"
        or not c["owner"]
        or not c["known"]
        or not c["needed"]
        or not c["references"]
        or not set(c["references"]) <= refs.keys()
        for c in checks.values()
    ):
        raise ValueError("Incomplete eligibility record.")
    return {
        "schema": "dataset-eligibility-v1",
        "scope": "public_metadata_only",
        "study": STUDY,
        "study_status": "PROPOSED",
        "question": registry["question"],
        "unit": registry["unit"],
        "purpose": purpose,
        "source": source,
        "identity": {
            k: item[k]
            for k in ("provider", "title", "identifier", "declared_license", "issue", "next_step")
        },
        "registry_date": registry["review_date"],
        "dossier_date": dossier_date,
        "evidence_depth": "source_dossier" if dossier_date else "registry_screen",
        "decision": "NOT CLEARED",
        "open_checks": len(checks),
        "checks": checks,
        "references": refs,
        "independence_verified": False,
        "release_verified": False,
        "mask_quality": "UNVERIFIED",
        "data_access_granted": False,
        "import_allowed": False,
        "mixing_allowed": False,
        "training_allowed": False,
        "calibration_allowed": False,
        "evaluation_allowed": False,
        "localization_allowed": False,
        "deployment_allowed": False,
        "automatic_rejection_allowed": False,
        "5f_b_allowed": False,
    }
