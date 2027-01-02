"""Matched comparisons on the fixed synthetic shape exercise, in integer millionths."""

from itertools import combinations

from factoryvision.domain import experiment_lab as shapes

FAMILIES = ("overall", "scratch", "compact")


def _difference(left, right, indices):
    """Difference of the same two floored means shown in the individual reports."""
    count = len(indices)
    return sum(right[i] for i in indices) // count - sum(left[i] for i in indices) // count


def _changes(left, right, indices, threshold):
    return {
        "gained": sum(left[i] < threshold <= right[i] for i in indices),
        "lost": sum(right[i] < threshold <= left[i] for i in indices),
        "delta_mean_ppm": _difference(left, right, indices),
    }


def _scores(run, rows, groups, threshold):
    """Recheck the totals before attributing a gain or loss to a particular view."""
    chosen = [step["shape"] for step in run["steps"]]
    values = [
        max(shapes.overlap(row["width"], row["height"], shape) for shape in chosen) for row in rows
    ]
    for family, ids in groups.items():
        if run["validation"][family] != {
            "views": len(ids),
            "matches": sum(values[i] >= threshold for i in ids),
            "mean_ppm": sum(values[i] for i in ids) // len(ids),
        }:
            raise ValueError("Validation summary changed.")
    return values


def compare(runs):
    """Only for rebuilt versions from one pinned exercise. Never score a paused search."""
    examples = shapes.examples()
    rows = [r for r in examples if r["role"] == "validation"]
    development_views = len(examples) - len(rows)
    groups = {
        family: [i for i, row in enumerate(rows) if family == "overall" or row["family"] == family]
        for family in FAMILIES
    }
    parents = sorted({row["parent"] for row in rows})
    threshold = runs[0]["recipe"]["match_ppm"]
    versions, scores, pairs = [], {}, []
    for run in runs:
        recipe = run["recipe"]
        if recipe["match_ppm"] != threshold or run["dataset_sha256"] != runs[0]["dataset_sha256"]:
            raise ValueError("Incompatible geometry.")
        key = f"{recipe['strategy']}-{recipe['max_shapes']}"
        scores[key] = _scores(run, rows, groups, threshold)
        used = len(run["steps"])
        versions.append(
            {
                "key": key,
                "strategy": recipe["strategy"],
                "limit": recipe["max_shapes"],
                "version_sha256": run["version_sha256"],
                "used": used,
                "stop": run["stop"],
                "development_iou_calls": development_views * len(recipe["pool"]),
                "validation_iou_calls": len(rows) * used,
                "validation": run["validation"],
            }
        )
    for base, other in combinations(versions, 2):
        same_limit = base["limit"] == other["limit"]
        if not same_limit and base["strategy"] != other["strategy"]:
            continue
        left, right = scores[base["key"]], scores[other["key"]]
        # Omit the entire pair of orientations, never a single related view.
        sensitivity = [
            _difference(left, right, [i for i, r in enumerate(rows) if r["parent"] != parent])
            for parent in parents
        ]
        pairs.append(
            {
                "reference": base["key"],
                "candidate": other["key"],
                "changed": "strategy" if same_limit else "limit",
                "by_family": {
                    name: _changes(left, right, ids, threshold) for name, ids in groups.items()
                },
                "omit_one_parent_delta_mean_ppm": [min(sensitivity), max(sensitivity)],
            }
        )
    return {
        "development_views": development_views,
        "validation_parents": len(parents),
        "validation_views": len(rows),
        "match_ppm": threshold,
        "versions": versions,
        "comparisons": pairs,
    }
