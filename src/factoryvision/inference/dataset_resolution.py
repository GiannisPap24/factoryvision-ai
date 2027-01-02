"""Audit one generated frame, derived RGB views and masks in original pixel coordinates."""

import numpy as np
from PIL import Image, ImageStat

from factoryvision.domain import resolution as geo
from factoryvision.inference import input_quality, uploads
from factoryvision.inference import resolution_example as fixture

VERSION = "1.0.0"


def _contrast(image, view):
    """Absolute mean luma difference between the fine line and a nearby background row."""
    left, top, right, bottom = view.bounds
    y = fixture.FINE_ROW
    if not (
        left <= fixture.FINE_START and right >= fixture.FINE_STOP and top <= y - 4 < y < bottom
    ):
        return None

    def mean(row):
        start = (fixture.FINE_START - left) // view.step
        end = (fixture.FINE_STOP - left) // view.step
        line = (row - top) // view.step
        with image.crop((start, line, end, line + 1)).convert("L") as strip:
            return ImageStat.Stat(strip).mean[0]

    return abs(mean(y) - mean(y - 4))


def _readings(image, view):
    readings = input_quality.measure_input(image, sharpness=True)
    return {
        **readings,
        "fine_line_contrast": _contrast(image, view),
        "within_dimension_limit": geo.fits(*image.size, uploads.MAX_SIDE),
    }


def _project(view, rgb, labels, reference, coverage, restored):
    """Check the supplied mask independently of the RGB resampler, then back-project."""
    if rgb.size != view.size or rgb.mode != "RGB" or labels.size != view.size or labels.mode != "L":
        raise ValueError("Unexpected view or mask geometry.")
    left, top, right, bottom = view.bounds
    region = np.s_[top:bottom, left:right]
    observed = np.asarray(labels)
    if observed.max() > fixture.FINE:
        raise ValueError("Unexpected mask label.")
    # Pillow's 2:1 nearest selects the lower-right centre sample of each 2x2 cell.
    offset = view.step // 2
    expected = reference[region][offset :: view.step, offset :: view.step]
    mismatch = int(np.count_nonzero(expected != observed))
    if view.step == 1:
        projected = observed
    else:
        with labels.resize((right - left, bottom - top), Image.Resampling.NEAREST) as expanded:
            projected = np.asarray(expanded)
    overlap = coverage[region] > 0
    disagreement = int(np.count_nonzero(overlap & (restored[region] != projected)))
    # Keep the first observation. Conflicting overlaps always block the plan.
    np.copyto(restored[region], projected, where=~overlap)
    coverage[region] += 1
    return {
        "mask_mismatch_pixels": mismatch,
        "overlap_disagreement_pixels": disagreement,
        "mask_aligned": mismatch == disagreement == 0,
    }


def _mark(reference, restored, covered, label):
    original = reference == label
    observed = restored == label
    return {
        "source_pixels": int(np.count_nonzero(original)),
        "uncovered_pixels": int(np.count_nonzero(original & ~covered)),
        "lost_in_covered_area": int(np.count_nonzero(original & covered & ~observed)),
        "retained_pixels": int(np.count_nonzero(original & observed)),
        "extra_pixels": int(np.count_nonzero(~original & observed)),
    }


def inspect(mode=geo.TILES, *, selected=None, shifted=False):
    """A closed rehearsal. Returns current numeric evidence and transient display images."""
    views = geo.plan(mode, selected)
    if type(shifted) is not bool or (shifted and mode != geo.TILES):
        raise ValueError("Invalid diagnostic selection.")
    source, mask = fixture.plate()
    reference = np.asarray(mask)
    coverage = np.zeros_like(reference)
    restored = np.zeros_like(reference)
    baseline = _readings(source, geo.FRAME)
    before = fixture.detail(source, mask, geo.FRAME)
    after = None
    rows = []
    for view in views:
        if view == geo.FRAME:
            rgb, labels = source, mask
        else:
            rgb, labels = fixture.derive(source, mask, view, offset=shifted)
        alignment = _project(view, rgb, labels, reference, coverage, restored)
        transform = "identity" if view == geo.FRAME else "crop"
        rows.append(
            {
                "id": view.code,
                "source_frame": geo.FRAME.code,
                "source_bounds_xyxy": list(view.bounds),
                "source_pixels_per_pixel_xy": [view.step, view.step],
                "rgb_transform": "box" if view.step == 2 else transform,
                "mask_transform": "nearest" if view.step == 2 else transform,
                **(baseline if view == geo.FRAME else _readings(rgb, view)),
                **alignment,
            }
        )
        if mode != geo.ORIGINAL and (preview := fixture.detail(rgb, labels, view)) is not None:
            after = preview

    covered = coverage > 0
    unique = int(np.count_nonzero(covered))
    marks = {
        "broad": _mark(reference, restored, covered, fixture.BROAD),
        "fine": _mark(reference, restored, covered, fixture.FINE),
    }
    flags = []
    if not all(row["within_dimension_limit"] for row in rows):
        flags.append("over_limit")
    if unique < reference.size:
        flags.append("coverage_gap")
    if not all(row["mask_aligned"] for row in rows):
        flags.append("misaligned_mask")
    if any(mark["lost_in_covered_area"] or mark["extra_pixels"] for mark in marks.values()):
        flags.append("changed_detail")
    return {
        "schema": "fv-resolution-review-v1",
        "rules_version": VERSION,
        "scope": "generated_only",
        "source": {
            "id": geo.FRAME.code,
            "source": "fictional-103",
            "part": "plate-01",
            "capture": "capture-01",
            "face": "A",
            "mm_per_pixel": None,
            **baseline,
        },
        "pixel_limit": geo.MAX_PIXELS,
        "bounds_convention": "zero_based_right_bottom_exclusive",
        "mode": mode,
        "mask_offset_x": int(shifted),
        "views": rows,
        "coverage": {
            "unique_source_pixels": unique,
            "uncovered_pixels": int(reference.size) - unique,
            "overlap_pixels": int(np.count_nonzero(coverage > 1)),
        },
        "marks": marks,
        "flags": flags,
        "geometry_status": "review_required" if flags else "preserved",
        "distinct_parts": 1,
        "study_admission_allowed": False,
        "training_allowed": False,
        "evaluation_allowed": False,
        "measurement_in_mm_allowed": False,
    }, {
        "overview": source.resize(geo.REDUCED.size, Image.Resampling.BOX),
        "before": before,
        "after": after,
    }
