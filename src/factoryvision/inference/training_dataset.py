"""Reproducible, generated-only development manifests. No path or archive input."""

from collections import Counter
from itertools import combinations

from factoryvision.domain import leakage
from factoryvision.domain import training_labels as labels
from factoryvision.domain import training_sources as sources
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import dataset_builder, dataset_leakage, training_intake
from factoryvision.inference import training_examples as examples

CASES = ("baseline", "annotations", "leakage")
SCHEMA = "fv-training-dataset-v1"


def _examples(source, case):
    inventory, annotations = [], []
    frames = {i: examples.render(source, i) for i in examples.IDS}
    pairs = (
        (a, b)
        for a, b in combinations(frames, 2)
        if dataset_leakage._visual(a, b, frames[a], frames[b])
    )
    groups = leakage.connected_groups(list(frames), pairs)
    matches = {i: group[0] for group in groups if len(group) > 1 for i in group}
    for number in examples.IDS:
        frame = frames[number]
        low, high = frame.convert("L").getextrema()
        crossing = case == "leakage" and number == 9
        inventory.append(
            {
                "id": number,
                "width": frame.width,
                "height": frame.height,
                "pixels": dataset_builder._features(frame)[0],
                "luma_span": high - low,
                "role": "train" if number <= 8 else "validation",
                "parent": 1 if crossing else number,
                "session": number,
                "similarity": matches.get(number, 0),
            }
        )
        annotations.append((number, examples.label(source, number)))
    if case == "annotations":
        # Five failures: bad geometry / ambiguous clear, alias, missing pair,
        # unknown class and mixed labels. The unmatched annotation remains visible.
        if source == sources.CR7:
            bad = (
                "5 0.1 0.5 0.5 0.25",
                "05 0.5 0.5 0.5 0.25",
                "7 0.5 0.5 0.5 0.25",
                "5 0.5 0.5 0.5 0.25\n1 0.15 0.15 0.1 0.1",
            )
        else:
            bad = ("Normal\nScratch", "scratch", "Unknown", "Rust\nCrack")
        annotations[:5] = [
            (1, bad[0]),
            (2, bad[1]),
            (11, annotations[2][1]),
            (4, bad[2]),
            (5, bad[3]),
        ]
    return inventory, annotations


def _assemble(source, inventory, annotations, *, declared=False):
    screen, groups = training_intake._inspect(
        inventory, release=source if declared else None, with_groups=True
    )
    by_id = {}
    for number, payload in annotations:
        if type(number) is not int or number < 1 or number in by_id:
            raise ValueError("Invalid annotation pairing.")
        by_id[number] = payload

    views = {}
    for row in inventory:
        key = row["id"]
        raw = by_id.pop(key, "")
        if declared and not training_intake.dimensions_ok(row, source):
            review = {
                "category": "unknown",
                "annotations": [],
                "issues": ["dimensions"],
                "scratch_negative": None,
                "part_decision": None,
            }
        else:
            review = labels.review(source, raw, row["width"], row["height"])
        if declared and (
            row["pixels"] in dataset_builder._practice_pixels()
            or row["pixels"] in dataset_builder._resolution_pixels()
        ):
            review["issues"].append("practice")
        views[key] = {**row, **review, "label_sha256": fingerprint(raw)}
    for group in groups:
        members = [views[key] for key in group]
        if {"train", "validation"} <= {r["role"] for r in members}:
            for row in members:
                row["issues"].append("crossing")
        if len({r["pixels"] for r in members}) < len(members) or any(
            r["similarity"] != 0
            or r["session"] is None
            or r["parent"] is None
            or not r["luma_span"]
            or r["role"] == "unassigned"
            for r in members
        ):
            for row in members:
                row["issues"].append("inventory")
        if any(r["issues"] for r in members):
            for row in members:
                if not row["issues"]:
                    row["issues"].append("linked_hold")

    counts = Counter()
    for row in views.values():
        row["assignment"] = "excluded" if row["issues"] else row["role"]
        counts[row["assignment"]] += 1
    hold = bool(by_id or counts["excluded"] or screen["result"] == "HOLD")
    return {
        "mapping": labels.vocabulary(source),
        "inventory_check": screen,
        "pairing": {
            "unmatched_annotations": len(by_id),
            "unmatched_sha256": fingerprint(sorted(by_id.items())),
        },
        "counts": {k: counts[k] for k in ("train", "validation", "excluded")},
        "status": "HOLD" if hold else "REVIEW_REQUIRED",
        "rows": [views[i] for i in sorted(views)],
    }


def manifest(source, case):
    if source not in sources.RECEIVABLE or case not in CASES:
        raise ValueError("Invalid generated dataset selection.")
    return {
        "schema": SCHEMA,
        "scope": "generated_only",
        "generator_version": examples.VERSION,
        "case": case,
        "transform": "RGB-original",
        "source_profile": source,
        "release_contents_verified": False,
        "data_access_granted": False,
        "training_allowed": False,
        "mixing_allowed": False,
        "evaluation_allowed": False,
        "deployment_allowed": False,
        "5f_b_allowed": False,
        **_assemble(source, *_examples(source, case)),
    }


def reproduce(source, case, expected=None):
    """Regenerate from a closed recipe. Never trust a checksum inside an uploaded manifest."""
    data = manifest(source, case)
    digest = fingerprint(data)
    if expected is not None and expected != digest:
        raise ValueError("Manifest does not match the retained digest.")
    if canonical(data) != canonical(manifest(source, case)):
        raise ValueError("Non-reproducible manifest.")
    return {
        "manifest": data,
        "manifest_sha256": digest,
        "reproduced": True,
        "expected_matched": expected is not None,
    }
