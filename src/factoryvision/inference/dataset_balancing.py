"""5K.1.6. Closed fictional plate records and a separate, unassigned bulk review."""

from collections import Counter

from factoryvision.domain import balancing as balance
from factoryvision.domain import label_harmonization as mapping
from factoryvision.inference import dataset_labels

VERSION = "1.0.0"

# Fixed fictional roles belong to this exercise only. No allocations are made here.
# Plate, dictionary, term, finish, simulated defect origin, number of related views.
_DEV = (
    ("P01", 101, "SC", "matte", "production", 3),
    ("P02", 101, "SC", "matte", "production", 2),
    ("P03", 101, "SC", "brushed", "induced", 1),
    ("P04", 101, "SC", "matte", "production", 1),
    ("P05", 101, "SC", "matte", "production", 2),
    ("P06", 101, "SC", "brushed", "production", 1),
    ("P07", 102, "LN", "polished", "induced", 2),
    ("P08", 102, "LN", "matte", "production", 1),
    ("P09", 101, "DT", "matte", "production", 2),
    ("P10", 101, "DT", "brushed", "production", 1),
    ("P11", 102, "D1", "matte", "production", 1),
    ("P12", 101, "WS", "matte", "rendered", 1),
    ("P13", 102, "DF", "matte", "production", 2),
    ("P14", 101, "OK", "brushed", "production", 1),
    ("P15", 101, "SC", None, "induced", 1),
)
_CAL = (
    ("C01", 101, "SC", "matte", "production", 2),
    ("C02", 102, "D1", "brushed", "production", 1),
    ("C03", 101, "DT", "matte", "production", 1),
)
_EVAL = (
    ("E01", 101, "DT", "matte", "production", 3),
    ("E02", 102, "LN", "brushed", "production", 1),
    ("E03", 102, "D1", "matte", "production", 2),
    ("E04", 101, "DT", "matte", "production", 1),
)
# Original dictionary entries, deliberately independent of the mapping implementation.
_TEXT = {
    "SC": "Surface scratch",
    "LN": "Scratch line",
    "DT": "Dent",
    "D1": "Impact dent",
    "WS": "Water stain",
    "DF": "Defect",
    "OK": "No visible defect",
}


def _term(record):
    if record["label_review_required"]:
        return None
    return record["labels"][0]["term"]


def _exercise(repeats):
    for partition, entries in zip(balance.PARTITIONS, (_DEV, _CAL, _EVAL), strict=True):
        for plate, source, code, finish, origin, count in entries:
            revision = {101: "A1", 102: "B1"}[source]
            record = mapping.harmonize(source, revision, ((code, _TEXT[code]),))
            if repeats and plate == "P01":
                count += 4
            for number in range(1, count + 1):
                yield balance.Observation(
                    f"{plate}-{number}",
                    plate,
                    f"capture-{plate}",
                    partition,
                    source,
                    _term(record),
                    finish,
                    origin,
                )


def _reference(groups):
    """Report raw fictional prevalence separately. Never pass it to the weighting function."""
    if any(group["issues"] for group in groups):
        raise ValueError("Review unresolved reference metadata.")
    return {
        "plates": len(groups),
        "views": sum(len(group["views"]) for group in groups),
        "defect_counts": dict(sorted(Counter(group["defect"] for group in groups).items())),
        "sampling_changed": False,
    }


def _base(scope):
    return {
        "schema": "fv-dataset-balance-v1",
        "rules_version": VERSION,
        "mapping_version": mapping.VERSION,
        "scope": scope,
        "sampling_unit": "plate",
        "study_admission_allowed": False,
        "training_allowed": False,
        "evaluation_allowed": False,
        "split_assignment_allowed": False,
        "independence_established": False,
    }


def report(*, axis="defect", method=balance.MODERATE, repeats=False):
    """Propose development probabilities without sampling, training or altering any record."""
    if type(repeats) is not bool:
        raise ValueError("Invalid repeat control.")
    groups = balance.group_views(tuple(_exercise(repeats)))
    return {
        **_base("fictional_plate_exercise"),
        "axis": axis,
        "method": method,
        "extra_views_on_p01": 4 if repeats else 0,
        "rare_below_plates": balance.RARE_BELOW,
        "development": balance.development(groups[balance.DEVELOPMENT], axis, method),
        "calibration": _reference(groups[balance.CALIBRATION]),
        "evaluation": _reference(groups[balance.EVALUATION]),
    }


def imported(samples):
    """No development designation or finish/origin evidence comes with a bulk import."""
    rows = dataset_labels.report(samples)["rows"]
    views = tuple(
        balance.Observation(
            row["sample"],
            str(row["parent"]),
            None,
            balance.UNASSIGNED,
            row["source"],
            _term(row),
            None,
            None,
        )
        for row in rows
    )
    groups = balance.group_views(views, unassigned=True)[balance.UNASSIGNED]
    return {
        **_base("unassigned_practice_views"),
        "selected_views": len(rows),
        "distinct_plates": len({view.plate for view in views}),
        "unassigned": groups,
        "weights_available": False,
    }
