"""Bounded geometric rehearsal for 5K.2. No detector, station data or fitted weights."""

from math import sqrt

from factoryvision.domain.training_sources import fingerprint

VERSION = "1.0.0"
BUDGETS = (5, 10, 15)
SCALES = (32, 64, 128, 256, 512)
# Each pair represents height / width. Integers keep recipes portable.
STANDARD = ((1, 2), (1, 1), (2, 1))
SLENDER = ((1, 8), (1, 1), (8, 1))
POOLS = {
    "standard": STANDARD,
    "slender": SLENDER,
    "expanded": ((1, 16), SLENDER[0], *STANDARD, SLENDER[-1], (16, 1)),
}
STRATEGIES = tuple(POOLS)
UNIT = 1_000_000


def examples():
    """Sixty invented parents. Each pair of orientations stays on the same side."""
    rows = []
    for group in range(60):
        # Twelve blocks of five. Each fifth parent is reserved before search.
        scratch = group // 5 % 3 != 2
        if scratch:
            width, height = 68 + 7 * (group % 41), 4 + (group * 11) % 23
        else:
            width, height = 40 + (group * 13) % 76, 30 + (group * 7) % 55
        for w, h in ((width, height), (height, width)):
            rows.append(
                {
                    "parent": group + 1,
                    "family": "scratch" if scratch else "compact",
                    "role": "validation" if group % 5 == 4 else "development",
                    "width": w,
                    "height": h,
                }
            )
    return rows


def recipe(strategy, budget):
    if type(strategy) is not str or strategy not in POOLS:
        raise ValueError("Unknown shape pool.")
    if type(budget) is not int or budget not in BUDGETS:
        raise ValueError("Invalid shape budget.")
    shapes = [
        [2 * round(s / sqrt(p / q) / 2), 2 * round(s * sqrt(p / q) / 2)]
        for p, q in POOLS[strategy]
        for s in SCALES
    ]
    return {
        "strategy": strategy,
        "max_shapes": budget,
        "pool": shapes,
        "search": "greedy_mean_iou_ppm_first_tie_stop_at_zero_gain",
        "metric": "shared_center_unclipped_iou_ppm_floor",
        "match_ppm": UNIT // 2,
        "engine_version": VERSION,
    }


def overlap(width, height, shape):
    """Intersection over union in millionths for two boxes sharing their centre."""
    w, h = shape
    area = min(w, width) * min(h, height)
    return UNIT * area // (w * h + width * height - area)


def _values(rows, shape):
    return [overlap(row["width"], row["height"], shape) for row in rows]


def _mean(values):
    return sum(values) // len(values)


def select_shapes(development, plan):
    """Only development views participate. Stop at a plateau or the requested cap."""
    if not development or any(row["role"] != "development" for row in development):
        raise ValueError("Expected development examples only.")
    scores = [_values(development, shape) for shape in plan["pool"]]
    best = [0] * len(development)
    steps = []
    for _ in range(plan["max_shapes"]):
        gains = [sum(max(0, v - b) for v, b in zip(row, best, strict=True)) for row in scores]
        chosen = gains.index(max(gains))
        if not gains[chosen]:
            break
        best = [max(v, b) for v, b in zip(scores[chosen], best, strict=True)]
        steps.append(
            {
                "shape": plan["pool"][chosen],
                "development_mean_ppm": _mean(best),
                "development_matches": sum(v >= plan["match_ppm"] for v in best),
            }
        )
    return steps


def evaluate(validation, steps, minimum):
    """Score only the final frozen selection, never query validation during the search."""
    if (
        not steps
        or {row["family"] for row in validation} != {"scratch", "compact"}
        or any(row["role"] != "validation" for row in validation)
    ):
        raise ValueError("Expected validation examples only.")
    by_family = {"scratch": [], "compact": []}
    overlaps = [_values(validation, step["shape"]) for step in steps]
    for row, values in zip(validation, zip(*overlaps, strict=True), strict=True):
        by_family[row["family"]].append(max(values))

    def summary(values):
        return {
            "views": len(values),
            "matches": sum(v >= minimum for v in values),
            "mean_ppm": _mean(values),
        }

    return {
        "overall": summary(by_family["scratch"] + by_family["compact"]),
        **{name: summary(values) for name, values in by_family.items()},
    }


def measure(development, validation, plan, dataset_sha256):
    if {r["parent"] for r in development} & {r["parent"] for r in validation}:
        raise ValueError("Related examples cross roles.")
    steps = select_shapes(development, plan)
    result = {
        "recipe": plan,
        "dataset_sha256": dataset_sha256,
        "steps": steps,
        "stop": "budget" if len(steps) == plan["max_shapes"] else "plateau",
        "validation": evaluate(validation, steps, plan["match_ppm"]),
    }
    return {**result, "version_sha256": fingerprint(result)}
