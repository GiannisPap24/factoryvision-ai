"""Deterministic fixed-fixture examples. The coordinates come from the generator."""

from dataclasses import replace

import numpy as np

from factoryvision.inference import visual_retrieval as retrieval

SCENARIOS = ("Earlier maps", "Close alternatives", "Weak signal", "Unknown pose")


def example(scenario):
    if scenario not in SCENARIOS:
        raise ValueError("Choose a generated scenario.")
    query = retrieval.Profile(
        "Q",
        "generated-Q",
        20,
        10,
        1,
        "generated",
        "plate",
        "Demo",
        "geometry",
        "fixture-v1",
        None,
        (256, 256),
        (64, 64),
        (15, 15, 85, 85),
        1.0,
    )
    y, x = np.indices((64, 64))
    radius = np.hypot(x - 32, y - 32)
    ring = np.clip(1 - abs(radius - 12) / 4, 0, 1)
    ring[(x > 32) & (abs(y - 32) < 5)] = 0
    trace = np.clip(1 - abs(x + y - 64) / 6, 0, 1) * (radius < 19)
    weak = np.zeros_like(ring)
    weak[32, 32] = 1

    def grid(values):
        return np.rint(values * 255).astype(np.uint8).tobytes()

    grids = {"Q": grid(weak if scenario == "Weak signal" else ring)}
    candidates = []

    def add(key, part, values, setup=1):
        candidates.append(
            replace(
                query,
                key=key,
                inspection="generated-" + key,
                saved=len(candidates) + 1,
                part=part,
                setup=setup,
            )
        )
        grids[key] = grid(values)

    add("A", 11, ring * 0.9)
    add("B", 12, ring * 0.89 if scenario == "Close alternatives" else np.roll(ring, 3, axis=1))
    add("C", 13, trace)
    add("D", 10, ring * 0.98)
    add("E", 14, weak)
    add("F", 15, ring)
    add("G", 16, ring * 0.95, setup=2)
    verified = set() if scenario == "Unknown pose" else set(grids) - {"Q"}
    return query, candidates, grids, retrieval.search(query, candidates, grids, verified=verified)
