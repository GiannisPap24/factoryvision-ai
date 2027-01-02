"""Apply a fictional annotation sheet to the fixed generated views, never to pixels."""

from collections import Counter

from factoryvision.domain import label_harmonization as mapping
from factoryvision.inference.dataset_examples import SAMPLES, validate_selection

# Independent source labels, not conclusions about the drawn patterns.
# Keep the raw wording here so a future dictionary edit cannot rewrite history.
_SHEET = {
    "FV-01": (101, "A1", (("SC", "Surface scratch"),)),
    "FV-02": (101, "A1", (("DT", "Dent"),)),
    "FV-03": (101, "A1", (("SC", "Surface scratch"), ("WS", "Water stain"))),
    "FV-04": (102, "B1", (("SC", "Surface contamination"),)),
    "FV-05": (102, "B1", (("LN", "Scratch line"),)),
    "FV-06": (102, "B1", (("DF", "Defect"),)),
    "FV-07": (101, "A1", (("OK", "No visible defect"),)),
    "FV-08": (101, "A1", (("OK", "No visible defect"), ("SC", "Surface scratch"))),
    "FV-09": (101, "A1", (("X9", "Unlisted pattern"),)),
    "FV-10": (102, "B1", (("D1", "Impact dent"), ("B2", "Raised bump"))),
    "FV-11": (102, "B1", ()),
    "FV-12": (102, "B1", (("LN", "Scratch line"), ("MK", "Possible mark"))),
}


def _record(sample):
    source, revision, labels = _SHEET[sample.code]
    if source != sample.source:
        raise ValueError("Source does not match the annotation sheet.")
    return {
        "sample": sample.code,
        "parent": sample.parent,
        "view": sample.view,
        **mapping.harmonize(source, revision, labels),
    }


def report(samples=SAMPLES, *, source=None, review_only=False):
    """A filtered, image-free snapshot. Every recorded count is for the visible selection."""
    validate_selection(samples)
    rows = [_record(sample) for sample in samples]
    if type(review_only) is not bool or (
        source is not None
        and (type(source) is not int or source not in {s.source for s in samples})
    ):
        raise ValueError("Invalid label filter.")
    rows = [
        row
        for row in rows
        if (source is None or row["source"] == source)
        and (not review_only or row["label_review_required"])
    ]
    counts = Counter(row["category"] for row in rows)
    return {
        "schema": "fv-label-harmonization-v1",
        "mapping_version": mapping.VERSION,
        "scope": "fictional_labels_only",
        "filters": {"source": source, "review_only": review_only},
        "summary": {
            "views": len(rows),
            "distinct_parents": len({row["parent"] for row in rows}),
            "label_review_required": sum(row["label_review_required"] for row in rows),
            "categories": {key: counts[key] for key in mapping.CATEGORIES},
        },
        "rows": rows,
        "study_admission_allowed": False,
        "training_allowed": False,
        "evaluation_allowed": False,
        "automatic_disposition_allowed": False,
    }
