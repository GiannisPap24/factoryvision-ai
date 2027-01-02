"""5K.1.4. Compare fixed synthetic renderings, never uploads, models or study rows."""

from dataclasses import asdict
from itertools import combinations

from PIL import ImageChops

from factoryvision.domain import leakage
from factoryvision.domain.leakage import View
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_examples as examples
from factoryvision.inference import uploads

VERSION = "1.0.0"
MAX_DELTA = 10

# Unreconciled copies have separate catalogue keys. Their pixel links must stand
# on their own. Only RV-10 has an explicit cross-source common part record.
_EXTRAS = (
    View("CP-03", 102, 2001, 1, 2001, "A", 2001, 1),
    View("CR-05", 101, 2002, 1, 2002, "A", 2002, 1),
    View("LT-07", 102, 2003, 1, 2003, "A", 2003, 1),
    View("RV-10", 101, 2004, 1, 1007, "B", 2004, 1),
)


def _view(sample):
    # Only two explicitly recorded bursts have consecutive frames.
    burst = sample.number in (4, 5, 10, 11)
    reverse = sample.number in (2, 8)
    return View(
        sample.code,
        sample.source,
        sample.parent,
        sample.view,
        sample.parent,
        "B" if reverse else "A",
        sample.parent if burst else sample.number,
        sample.view if burst else 1,
    )


def _crop_offset(large, small):
    """Search one RGB scanline, then verify every channel of every row."""
    w, h = small.size
    if w > large.width or h > large.height:
        return None
    # Prefer the most varied line to avoid rechecking repeated stripes.
    pixels = small.tobytes()
    width = 3 * w
    lines = [pixels[i : i + width] for i in range(0, len(pixels), width)]
    anchor = max(range(h), key=lambda i: len(set(lines[i])))
    stride = 3 * large.width
    raw = large.tobytes()
    start = anchor * stride
    while (pos := raw.find(lines[anchor], start)) != -1:
        start = pos + 1
        y, x = divmod(pos, stride)
        top = y - anchor
        if x % 3 or x + width > stride or top + h > large.height:
            continue
        if all(
            raw[(top + i) * stride + x : (top + i) * stride + x + width] == line
            for i, line in enumerate(lines)
        ):
            return [x // 3, top]
    return None


def _visual(a, b, left, right):
    if left.size == right.size:
        peak = max(high for low, high in ImageChops.difference(left, right).getextrema())
        if peak == 0:
            return {"kind": "exact_pixels"}
        if peak <= MAX_DELTA:
            return {"kind": "near_pixels", "max_channel_delta": peak}
        return None
    if right.width * right.height > left.width * left.height:
        a, b, left, right = b, a, right, left
    offset = _crop_offset(left, right)
    if offset is not None:
        return {"kind": "exact_crop", "inside": a, "crop": b, "offset_xy": offset}
    return None


def _links(views, images):
    for a, b in combinations(views, 2):
        reasons = leakage.provenance(a, b)
        visual = _visual(a.code, b.code, images[a.code], images[b.code])
        if visual or reasons:
            yield {
                "left": a.code,
                "right": b.code,
                "cross_source": a.source != b.source,
                "provenance": reasons,
                "visual": visual,
            }


def _simulate(groups, codes, grouped):
    # Hypothetical buckets solely to demonstrate the constraint. No allocator,
    # persisted assignments, eligibility changes or proposal capabilities.
    units = groups if grouped else [(code,) for code in codes]
    layout = {
        code: ds.SPLITS[index % len(ds.SPLITS)] for index, unit in enumerate(units) for code in unit
    }
    conflicts = leakage.audit_layout(groups, layout, ds.SPLITS)
    return layout, conflicts


def inspect(samples=None, *, grouped=False):
    """Return a metadata report and transient previews from the same closed selection."""
    if type(grouped) is not bool:
        raise ValueError("Invalid practice layout.")
    gallery = samples is None
    selected = examples.SAMPLES if gallery else samples
    examples.validate_selection(selected)
    views = tuple(_view(sample) for sample in selected)
    images = {
        sample.code: uploads.decode_upload(examples.render(sample.number)) for sample in selected
    }
    if gallery:
        views += _EXTRAS
        images.update(examples.leakage_probes())

    codes = [view.code for view in views]
    links = list(_links(views, images))
    groups = leakage.connected_groups(codes, ((p["left"], p["right"]) for p in links))
    layout, conflicts = _simulate(groups, codes, grouped)
    rows = []
    for view in views:
        image = images[view.code]
        rows.append(
            {
                **asdict(view),
                "width": image.width,
                "height": image.height,
                "simulated_split": layout[view.code],
            }
        )
    return {
        "schema": "fv-leakage-review-v1",
        "rules_version": VERSION,
        "max_channel_delta": MAX_DELTA,
        "scope": "generated_gallery" if gallery else "imported_practice_views",
        "simulation": "by_group" if grouped else "by_view",
        "summary": {
            "views": len(rows),
            "pairs_checked": len(rows) * (len(rows) - 1) // 2,
            "linked_pairs": len(links),
            "cross_source_pairs": sum(link["cross_source"] for link in links),
            "groups": len(groups),
            "conflicting_groups": len(conflicts),
        },
        "rows": rows,
        "links": links,
        "groups": [
            {"members": list(group), "crosses_split": group in conflicts} for group in groups
        ],
        "layout_status": "blocked" if conflicts else "no_detected_crossing",
        "independence_established": False,
        "split_assignment_allowed": False,
        "study_admission_allowed": False,
        "training_allowed": False,
        "evaluation_allowed": False,
    }, images
