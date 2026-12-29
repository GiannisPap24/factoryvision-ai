"""Scalar pre-shift evidence from generated images and disposable roles."""

import json
from dataclasses import replace

import pytest
from PIL import Image, ImageDraw
from test_inspection_access import station as station

from factoryvision.inference import inspection_access as access
from factoryvision.inference import shift_check as shift


def card(n=1, *, setup=15):
    with Image.new("RGB", (200, 100), (10, 10, 10)) as image:
        ImageDraw.Draw(image).rectangle((50, 20, 149, 79), fill=(100, 100, 100))
        return shift.measure(
            image, "cashew", "Upload", setup, n, (25, 20, 75, 80), "Unknown", "Automatic"
        )


def test_separate_background_edges_and_placement():
    baseline = card()
    row = baseline.reference
    assert row.placement == (50, 50, 50, 60)
    assert (row.brightness, row.background, row.edge, row.spread) == (100, 10, 0, 0)
    with Image.new("RGB", (200, 100), (50, 50, 50)) as image:
        draw = ImageDraw.Draw(image)
        for x in range(60, 160):
            v = 0 if x % 2 else 240
            draw.line((x, 30, x, 89), fill=(v, v, v))
        new = shift.measure(image, "cashew", "Upload", 15, 2, (30, 30, 80, 90), "Manual", "Unknown")
    second = baseline.advance(new)
    assert second.reference == row
    point = second.previous
    assert point.placement == (55, 60, 50, 60) and point.background == 50 and point.spread == 0
    assert point.brightness == 120 and point.edge == pytest.approx(
        240 * (99 * 60 / (99 * 60 + 100 * 59)) ** 0.5
    )
    assert point.focus == "Unknown" and point.exposure == "Manual"
    payload = shift.issue(second, approved=True)
    assert shift.load(payload) == second and len(payload) < 1024
    third = second.advance(card(3))
    assert third.previous.shift == 3 and third.reference == row
    assert set(json.loads(payload)["readings"]) == {
        "category",
        "source",
        "setup",
        "width",
        "height",
        "previous",
        "reference",
    }


@pytest.mark.parametrize(
    "change",
    [{"setup": 7}, {"width": 64}, {"height": 97}, {"source": "Camera"}, {"category": "manual"}],
)
def test_mismatched_setups(change):
    with pytest.raises(ValueError, match="Match setup"):
        card().advance(replace(card(2), **change))


@pytest.mark.parametrize("n", [1, 2, 4, 50])
def test_missing_or_repeated_shift(n):
    with pytest.raises(ValueError, match="consecutive"):
        card().advance(card(2)).advance(card(n))


@pytest.mark.parametrize(
    "change",
    [
        {"shift": True},
        {"shift": 0},
        {"exposure": "Locked"},
        {"edge": float("inf")},
        {"brightness": -2.0},
        {"focus": None},
        {"box": (5, 6, 7, 9)},
        {"box": (False, 1, 77, 66)},
        {"box": (0, 0, 100, 100)},
    ],
)
def test_invalid_readings(change):
    with pytest.raises(ValueError):
        replace(card().reference, **change)


def test_card_integrity_and_size():
    payload = shift.issue(card(), approved=True)
    for data in (
        payload + b" ",
        payload.replace(b"100.0", b"101.0"),
        payload.replace(b'"setup":15', b'"setup":15,"setup":15'),
        b"{}",
        None,
        b"[" * 1400,
        b"x" * 4097,
        bytes([255]),
        b'{"readings":{"reference":null}}',
    ):
        with pytest.raises(ValueError, match="Invalid shift card"):
            shift.load(data)
    for approval in (False, None, 1):
        with pytest.raises(ValueError):
            shift.issue(card(), approved=approval)
    with Image.new("RGB", (63, 63)) as image, pytest.raises(ValueError):
        shift.measure(image, "manual", "Upload", 1, 1, (20, 20, 80, 80), "Unknown", "Unknown")


def test_only_current_supervisor_can_issue_on_enrolled_station(tmp_path, station):
    users, _ = station
    for actor in ("operator", "reader", "administrator", "researcher"):
        with access.bind(tmp_path, users[actor]), pytest.raises(access.Denied):
            shift.issue(card(), approved=True)
    with access.bind(tmp_path, users["supervisor"]):
        payload = shift.issue(card(), approved=True)
        assert b"shift-supervisor" not in payload and b"image" not in payload
        access.disable(tmp_path, users["administrator"], "shift-supervisor")
        with pytest.raises(access.Denied):
            shift.issue(card(), approved=True)
