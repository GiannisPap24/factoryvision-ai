"""Descriptive changes across explicitly recorded, equal-size captures."""

import json
from dataclasses import asdict, dataclass
from statistics import mean

from factoryvision.inference import inspection_access as access
from factoryvision.inference.uploads import MAX_PIXELS, MAX_SIDE

LIMIT = 20


def _reading(value):
    return type(value) in (float, int) and 0 <= value <= 255


@dataclass(frozen=True, slots=True)
class TrialMeasure:
    """One channel of a three-repeat, two-change, one-return comparison."""

    baseline_min: float
    baseline_max: float
    baseline_mean: float
    changed_mean: float
    changed_minus_baseline: float
    return_value: float
    return_minus_baseline: float
    return_position: str


def _compare(values):
    baseline, changed, last = values[:3], values[3:5], values[5]
    low, high = min(baseline), max(baseline)
    initial, adjusted = mean(baseline), mean(changed)
    position = "below" if last < low else "above" if last > high else "within"
    return TrialMeasure(
        low, high, initial, adjusted, adjusted - initial, last, last - initial, position
    )


@dataclass(frozen=True, slots=True)
class Series:
    width: int
    height: int
    points: tuple[tuple[float, float | None], ...]

    def __post_init__(self):
        if (
            any(type(n) is not int or not 1 <= n <= MAX_SIDE for n in (self.width, self.height))
            or self.width * self.height > MAX_PIXELS
            or type(self.points) is not tuple
            or not 1 <= len(self.points) <= LIMIT
        ):
            raise ValueError("Invalid capture series.")
        single = self.width == self.height == 1
        for point in self.points:
            if (
                type(point) is not tuple
                or len(point) != 2
                or not _reading(point[0])
                or not (point[1] is None if single else _reading(point[1]))
            ):
                raise ValueError("Invalid capture reading.")

    @property
    def changes(self):
        first, edge = self.points[0]
        return tuple(
            (level - first, None if rms is None else rms - edge) for level, rms in self.points
        )

    def six_shot(self) -> dict[str, TrialMeasure | None]:
        """Use every recorded value or decline to interpret the series."""
        if len(self.points) != 6:
            raise ValueError("The six-shot check needs exactly six recorded readings.")
        levels, edges = zip(*self.points, strict=True)
        return {
            "mean_luma": _compare(levels),
            "edge_contrast_rms": None if edges[0] is None else _compare(edges),
        }

    def json_bytes(self, source: str, *, six_shot: bool = False) -> bytes:
        if type(source) is not str or source not in ("Upload", "Camera"):
            raise ValueError("Unknown capture source.")
        access.session_action("export", "capture-readings")
        doc = {
            "schema": "capture-readings-v1",
            "notice": "Session measurements only. No focus, product quality or model decision.",
            "source": source,
            "width_px": self.width,
            "height_px": self.height,
            "reference_reading": 1,
            "readings": [
                {
                    "reading": n,
                    "mean_luma": level,
                    "edge_contrast_rms": edge,
                    "mean_luma_minus_reference": delta,
                    "edge_contrast_rms_minus_reference": edge_delta,
                }
                for n, ((level, edge), (delta, edge_delta)) in enumerate(
                    zip(self.points, self.changes, strict=True), 1
                )
            ],
        }
        if six_shot:
            doc.update(
                schema="capture-six-shot-v1",
                protocol={
                    "baseline": [1, 2, 3],
                    "changed": [4, 5],
                    "return": 6,
                    "conditions": "Assumed from order. Setup and device identity unverified.",
                    "comparison": "Return position uses the inclusive baseline min to max.",
                },
                summary={
                    key: None if metric is None else asdict(metric)
                    for key, metric in self.six_shot().items()
                },
            )
        return (json.dumps(doc, allow_nan=False, indent=2) + "\n").encode()
