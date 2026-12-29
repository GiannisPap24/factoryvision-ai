"""Deterministic geometry assigned by design before any visual comparison."""

from dataclasses import replace

import numpy as np

from factoryvision.inference import retrieval_evaluation as study
from factoryvision.inference.visual_retrieval import Profile

CLASSES = ("Horizontal", "Vertical", "Ring", "Cross")
_TEMPLATE = Profile(
    "template",
    "generated",
    1,
    1,
    1,
    "generated",
    "plate",
    "Demo",
    "geometry",
    "study-fixture-v1",
    None,
    (256, 256),
    (64, 64),
    (15, 15, 85, 85),
    1.0,
)


def _grid(shape, dx, dy, peak):
    y, x = np.indices((64, 64)) - 32
    x -= dx
    y -= dy
    horizontal = (abs(x) <= 14) & (abs(y) <= 2)
    vertical = (abs(y) <= 14) & (abs(x) <= 2)
    radius = np.hypot(x, y)
    mark = {
        "Horizontal": horizontal,
        "Vertical": vertical,
        "Cross": horizontal | vertical,
        "Ring": abs(radius - 12) <= 2,
        "Diagonal": (abs(x - y) <= 2) & (radius <= 17),
        "Dot": radius <= 4,
    }[shape]
    return (mark * peak).astype(np.uint8).tobytes()


def partitions():
    gallery, queries, labels = [], [], {}

    def add(target, label, dx, dy, peak, *, registered=True):
        number = len(labels) + 1
        key = ("G" if target is gallery else "Q") + f"{len(target) + 1:02}"
        labels[key] = label
        p = replace(_TEMPLATE, key=key, inspection="fixture-" + key, saved=number, part=number)
        target.append(study.Item(p, number, registered, _grid(label, dx, dy, peak)))

    for shape in CLASSES:
        add(gallery, shape, -1, 0, 240)
        add(gallery, shape, 1, 0, 240)
    for shape in CLASSES:
        add(queries, shape, 1, 0, 218)
        add(queries, shape, 0, 0, 226)
        add(queries, shape, 5, 5, 238)
    add(queries, "Ring", 0, 1, 12)
    add(queries, "Cross", 1, 1, 232, registered=False)
    for shape in ("Diagonal", "Dot"):
        add(queries, shape, 0, 0, 221)
        add(queries, shape, 6, -3, 207)
    return tuple(gallery), tuple(queries), labels


def run():
    return study.evaluate(*partitions())
