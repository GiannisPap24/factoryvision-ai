"""Known raster controls for scale, mask alignment and unique source coverage."""

import json
from io import BytesIO
from itertools import combinations

import numpy as np
import pytest
from PIL import Image
from test_dataset_builder import row

from factoryvision.domain import resolution as geo
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_import as bulk
from factoryvision.inference import dataset_resolution as service
from factoryvision.inference import resolution_example as fixture


def _png(image):
    buf = BytesIO()
    image.save(buf, "PNG", compress_level=1)
    return buf.getvalue()


def _check_report(data):
    assert json.loads(json.dumps(data, allow_nan=False)) == data
    assert data["scope"] == "generated_only" and data["rules_version"] == "1.0.0"
    assert data["distinct_parts"] == 1
    assert data["source"]["mm_per_pixel"] is None
    assert not any(
        data[key + "_allowed"]
        for key in ("study_admission", "training", "evaluation", "measurement_in_mm")
    )
    assert not any(
        s in json.dumps(data) for s in ("filename", "sha256", "data:image", "base64", "payload")
    )
    for mark in data["marks"].values():
        assert (
            mark["source_pixels"]
            == mark["retained_pixels"] + mark["uncovered_pixels"] + mark["lost_in_covered_area"]
        )
    for entry in data["views"]:
        assert entry["source_frame"] == data["source"]["id"] == "R1"
        assert entry["pixels"] == entry["width"] * entry["height"]
        assert 0 < entry["luma_mean"] < 255 and entry["edge_contrast_rms"] > 0
        x, y, u, v = entry["source_bounds_xyxy"]
        sx, sy = entry["source_pixels_per_pixel_xy"]
        assert (u - x, v - y) == (sx * entry["width"], sy * entry["height"])


def test_native_reference_exceeds_the_original_limit():
    data, previews = service.inspect(geo.ORIGINAL)
    _check_report(data)
    assert data["flags"] == ["over_limit"] and data["source"]["pixels"] == 5018400
    assert data["source"]["fine_line_contrast"] == 117
    assert data["views"][0]["source_bounds_xyxy"] == [0, 0, 2448, 2050]
    assert data["views"][0]["rgb_transform"] == "identity"
    assert previews["after"] is None
    image, _ = fixture.plate()
    with pytest.raises(ds.Rejected, match="2.5 MP"):
        row(payload=_png(image))
    assert geo.MAX_PIXELS == 2_500_000
    ds._dimensions(2000, 1250)
    for size in [(2001, 1250), (2500001, 1), (4097, 64), (64, 63), (64.0, 64), (True, 90)]:
        with pytest.raises(ds.Rejected):
            ds._dimensions(*size)


def test_half_scale_preserves_frame_and_loses_the_fine_mark():
    data, previews = service.inspect(geo.HALF)
    _check_report(data)
    assert data["coverage"] == {
        "unique_source_pixels": 5018400,
        "uncovered_pixels": 0,
        "overlap_pixels": 0,
    }
    assert data["flags"] == ["changed_detail"]
    assert data["geometry_status"] == "review_required"
    (view,) = data["views"]
    assert (view["width"], view["height"]) == (1224, 1025)
    assert view["within_dimension_limit"] and view["source_pixels_per_pixel_xy"] == [2, 2]
    assert (view["rgb_transform"], view["mask_transform"]) == ("box", "nearest")
    assert view["mask_aligned"] and view["fine_line_contrast"] == 58
    assert data["marks"]["fine"] == {
        "source_pixels": 336,
        "retained_pixels": 0,
        "lost_in_covered_area": 336,
        "uncovered_pixels": 0,
        "extra_pixels": 0,
    }
    assert data["marks"]["broad"]["lost_in_covered_area"] > 0
    assert data["marks"]["broad"]["extra_pixels"] > 0
    # Compare the actual line and corresponding mask in the displayed crops.
    assert previews["before"].getpixel((24, 148)) == (255, 255, 255)
    assert previews["after"].getpixel((24, 148)) == (0, 0, 0)
    assert previews["overview"].size == (1224, 1025)


def test_complete_native_tiles_reproduce_the_source_and_mask():
    data, previews = service.inspect()
    _check_report(data)
    assert data["geometry_status"] == "preserved" and not data["flags"]
    assert data["coverage"] == {
        "unique_source_pixels": 5018400,
        "uncovered_pixels": 0,
        "overlap_pixels": 283776,
    }
    assert all(v["mask_aligned"] and v["within_dimension_limit"] for v in data["views"])
    assert [v["fine_line_contrast"] for v in data["views"]] == [None, None, None, 117]
    assert previews["before"].tobytes() == previews["after"].tobytes()
    image, mask = fixture.plate()
    rgb = Image.new("RGB", image.size)
    labels = Image.new("L", image.size)
    for view in geo.TILE_VIEWS:
        part, annotation = fixture.derive(image, mask, view)
        assert part.size == annotation.size == (1256, 1057)
        rgb.paste(part, view.bounds)
        labels.paste(annotation, view.bounds)
    assert image.tobytes() == rgb.tobytes() and mask.tobytes() == labels.tobytes()
    assert data["marks"]["broad"]["retained_pixels"] == mask.histogram()[1]
    assert data["marks"]["fine"]["retained_pixels"] == mask.histogram()[2] == 336


@pytest.mark.parametrize("shifted", [False, True])
def test_every_nonempty_selection_and_offset(shifted):
    for count in range(1, 5):
        for chosen in combinations(geo.TILE_CODES, count):
            data, previews = service.inspect(selected=chosen[::-1], shifted=shifted)
            _check_report(data)
            assert [v["id"] for v in data["views"]] == list(chosen)
            assert ("misaligned_mask" in data["flags"]) == shifted
            assert ("coverage_gap" in data["flags"]) == (count < 4)
            assert ("changed_detail" in data["flags"]) == shifted
            assert (data["geometry_status"] == "preserved") == (count == 4 and not shifted)
            fine = data["marks"]["fine"]
            assert (previews["after"] is not None) == ("R1-4" in chosen)
            assert fine["uncovered_pixels"] == (0 if "R1-4" in chosen else 336)
            assert fine["lost_in_covered_area"] == int(shifted and "R1-4" in chosen)
            assert (
                data["coverage"]["uncovered_pixels"] + data["coverage"]["unique_source_pixels"]
                == 5018400
            )
            if chosen == geo.TILE_CODES[:3]:
                assert data["coverage"]["uncovered_pixels"] == 1183656
                assert fine["retained_pixels"] == 0


def test_overlapping_masks_cannot_overwrite_a_conflict():
    first, second, *_ = geo.TILE_VIEWS
    image, mask = fixture.plate()
    ref = np.asarray(mask)
    coverage = np.zeros_like(ref)
    restored = np.zeros_like(ref)
    rgb, annotation = fixture.derive(image, mask, first)
    service._project(first, rgb, annotation, ref, coverage, restored)
    rgb, annotation = fixture.derive(image, mask, second)
    annotation.putpixel((0, 0), 2)
    result = service._project(second, rgb, annotation, ref, coverage, restored)
    assert result == {
        "mask_aligned": False,
        "mask_mismatch_pixels": 1,
        "overlap_disagreement_pixels": 1,
    }
    assert restored[0, second.bounds[0]] == 0
    with pytest.raises(ValueError, match="geometry"):
        service._project(second, rgb, annotation.crop((0, 0, 10, 10)), ref, coverage, restored)
    annotation.putpixel((0, 0), 255)
    with pytest.raises(ValueError, match="label"):
        service._project(second, rgb, annotation, ref, coverage, restored)


def test_unknown_modes_and_ambiguous_origins_fail_closed():
    assert geo.REDUCED.source_box((2, 6, 1224, 1025)) == (4, 12, 2448, 2050)
    assert geo.TILE_VIEWS[-1].source_box((0, 0, 1, 1)) == (1192, 993, 1193, 994)
    for box in ([], (1, 1, 1, 2), (-1, 0, 1, 1), (0, 0, 1225, 1025), (0, 0, True, 1)):
        with pytest.raises(ValueError):
            geo.REDUCED.source_box(box)
    for mode, selected in (
        ("bad", None),
        (geo.HALF, ()),
        (geo.TILES, []),
        (geo.TILES, ()),
        (geo.TILES, ("R1-1",) * 2),
        (geo.TILES, ("R1-5",)),
    ):
        with pytest.raises(ValueError):
            service.inspect(mode, selected=selected)
    for mode, offset in ((geo.HALF, True), (geo.ORIGINAL, True), (geo.TILES, 1)):
        with pytest.raises(ValueError):
            service.inspect(mode, shifted=offset)


def test_practice_outputs_are_excluded_but_same_size_control_is_allowed():
    for image in fixture.protected_views():
        assert image.size in fixture.RESTRICTED_SIZES
        with pytest.raises(ds.Rejected, match="Generated resolution"):
            row(payload=_png(image))
    for mode in geo.MODES:
        _, previews = service.inspect(mode)
        for image in previews.values():
            if image is not None:
                assert ds._features(image)[0] in ds._resolution_pixels()
    assert bulk.preview((_png(previews["overview"]),)).rows[0].reason == bulk.UNKNOWN
    for size in fixture.RESTRICTED_SIZES:
        blank = Image.new("RGB", size, "grey")
        assert row(payload=_png(blank)).record.width == size[0]
