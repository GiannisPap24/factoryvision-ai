"""Cross-source links in fabricated records, never evidence of real independence."""

import json
from dataclasses import replace
from io import BytesIO
from itertools import permutations, product

import pytest
from PIL import Image
from test_dataset_builder import row

from factoryvision.domain import leakage
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_examples as examples
from factoryvision.inference import dataset_import as bulk
from factoryvision.inference import dataset_leakage as service


def test_rehearsal_detects_derived_images_and_preserves_every_view():
    data, images = service.inspect()
    assert data["summary"] == {
        "views": 16,
        "pairs_checked": 120,
        "linked_pairs": 9,
        "cross_source_pairs": 5,
        "groups": 8,
        "conflicting_groups": 5,
    }
    assert list(images) == [r["code"] for r in data["rows"]]
    assert data["scope"] == "generated_gallery" and data["layout_status"] == "blocked"
    assert data["rules_version"] == "1.0.0" and data["max_channel_delta"] == 10
    visual = {
        (link["left"], link["right"]): link["visual"] for link in data["links"] if link["visual"]
    }
    assert visual == {
        ("FV-03", "CP-03"): {"kind": "exact_pixels"},
        ("FV-05", "CR-05"): {
            "kind": "exact_crop",
            "inside": "FV-05",
            "crop": "CR-05",
            "offset_xy": [51, 40],
        },
        ("FV-07", "LT-07"): {"kind": "near_pixels", "max_channel_delta": 7},
    }
    assert all(
        link["cross_source"] and not link["provenance"] for link in data["links"] if link["visual"]
    )
    assert [link["provenance"] for link in data["links"] if link["right"] == "RV-10"] == [
        ["same_part", "opposite_faces"],
        ["same_part", "opposite_faces"],
    ]
    assert data["groups"][2] == {"members": ["FV-04", "FV-05", "CR-05"], "crosses_split": True}
    assert data["groups"][4]["members"] == ["FV-07", "FV-08", "LT-07"]
    assert json.loads(json.dumps(data)) == data
    assert not any(
        key in json.dumps(data) for key in ("filename", "sha256", "payload", ".png", "data:image")
    )


def test_copy_is_not_mistaken_for_a_source_101_bulk_file():
    copy = examples.leakage_copy()
    assert copy not in (examples.render(3), examples.render(3, compression=0))
    assert bulk.preview((copy,)).rows[0].reason == bulk.UNKNOWN
    with pytest.raises(ds.Rejected):
        bulk.import_session((copy,))
    with Image.open(BytesIO(copy)) as decoded:
        assert decoded.tobytes() == examples.leakage_probes()["CP-03"].tobytes()


def test_grouped_comparison_never_unlocks_an_assignment():
    before, _ = service.inspect()
    after, _ = service.inspect(grouped=True)
    assert before["links"] == after["links"]
    assert after["summary"]["conflicting_groups"] == 0
    assert after["layout_status"] == "no_detected_crossing"
    for data in (before, after):
        assert data["independence_established"] is False
        for key in ("training", "evaluation", "split_assignment", "study_admission"):
            assert data[key + "_allowed"] is False
        splits = {r["code"]: r["simulated_split"] for r in data["rows"]}
        assert set(splits.values()) == set(ds.SPLITS)
        for group in data["groups"]:
            assert group["crosses_split"] is (len({splits[c] for c in group["members"]}) > 1)
    assert service.inspect()[0] == before


def test_matches_are_computed_from_pixels_and_do_not_depend_on_names():
    large = Image.new("RGB", (14, 11))
    large.putpixel((13, 10), (96, 87, 16))
    small = large.crop((9, 7, 14, 11))
    assert service._visual("a", "b", small, large) == {
        "kind": "exact_crop",
        "inside": "b",
        "crop": "a",
        "offset_xy": [9, 7],
    }
    small.putpixel((3, 3), (20, 21, 22))
    assert service._visual("a", "b", large, small) is None
    assert service._visual("a", "b", small, Image.new("RGB", (4, 6))) is None
    other = large.copy()
    other.putpixel((0, 0), (0, 10, 0))
    assert service._visual("a", "b", large, other)["kind"] == "near_pixels"
    other.putpixel((0, 0), (0, 11, 0))
    assert service._visual("a", "b", large, other) is None


def test_no_catalogue_code_can_force_a_visual_match(monkeypatch):
    images = examples.leakage_probes()
    images["CR-05"].putpixel((0, 0), (255, 2, 34))
    images["CP-03"].putpixel((0, 0), (255, 2, 34))
    images["LT-07"].putpixel((0, 0), (255, 2, 34))
    monkeypatch.setattr(examples, "leakage_probes", lambda: images)
    data, _ = service.inspect()
    assert not any(link["visual"] for link in data["links"])
    assert data["summary"]["groups"] == 11


def test_source_local_parent_ids_and_acquisition_links_are_distinct():
    a = leakage.View("M", 101, 7, 1, 7, "A", 18, 1)
    b = leakage.View("N", 102, 7, 2, 11, "B", 19, 2)
    assert leakage.provenance(a, b) == []
    assert leakage.provenance(a, replace(b, capture=18)) == ["shared_capture", "adjacent_frames"]
    assert leakage.provenance(a, replace(b, capture=18, frame=9)) == ["shared_capture"]
    assert leakage.provenance(a, replace(b, source=101)) == ["same_part", "opposite_faces"]
    assert leakage.provenance(a, replace(b, part=7, face="A")) == ["same_part"]


def test_every_layout_and_link_order_in_a_chain_and_an_isolate():
    codes = ("A", "B", "C", "D", "E")
    edges = [("C", "D"), ("A", "B"), ("B", "C")]
    for order in permutations(edges):
        groups = leakage.connected_groups(codes, order)
        assert groups == (codes[:4], ("E",))
    for splits in product(ds.SPLITS, repeat=5):
        result = leakage.audit_layout(groups, dict(zip(codes, splits, strict=True)), ds.SPLITS)
        assert result == (() if len(set(splits[:4])) == 1 else (codes[:4],))
    for layout in ({}, dict.fromkeys(codes, "unknown"), dict.fromkeys((*codes, "F"), ds.DEV)):
        with pytest.raises(ValueError):
            leakage.audit_layout(groups, layout, ds.SPLITS)
    for ids, pairs in [((), []), (("A", "A"), []), (codes, [("A", "A")]), (codes, [("Z", "B")])]:
        with pytest.raises(ValueError):
            leakage.connected_groups(ids, pairs)


def test_import_selection_is_closed_and_ordered(monkeypatch):
    def forbidden():
        pytest.fail("A subset must never add gallery views")

    monkeypatch.setattr(examples, "leakage_probes", forbidden)
    selected = (examples.SAMPLES[4], examples.SAMPLES[2], examples.SAMPLES[3])
    data, images = service.inspect(selected)
    assert list(images) == ["FV-05", "FV-03", "FV-04"]
    assert data["scope"] == "imported_practice_views"
    assert data["summary"]["conflicting_groups"] == 1
    assert data["links"][0]["provenance"] == ["same_part", "shared_capture", "adjacent_frames"]
    assert service.inspect(selected[:1])[0]["links"] == []
    for bad in [(), [selected[0]], selected * 2, (replace(selected[0], source=101),), (1,)]:
        with pytest.raises(ValueError):
            service.inspect(bad)
    with pytest.raises(ValueError):
        service.inspect(grouped=1)


def test_all_generated_comparison_pixels_excluded_from_study():
    for image in examples.leakage_probes().values():
        buffer = BytesIO()
        image.save(buffer, "PNG", compress_level=1)
        with pytest.raises(ds.Rejected, match="Generated bulk practice"):
            row(payload=buffer.getvalue())
