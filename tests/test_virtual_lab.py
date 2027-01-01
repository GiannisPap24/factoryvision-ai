"""Known raster geometry and controlled perturbations. No captured inputs."""

from dataclasses import replace
from math import dist

import numpy as np
import pytest

from factoryvision import virtual_lab as lab
from factoryvision.inference import surface_difference


@pytest.mark.parametrize("texture", lab.TEXTURES)
@pytest.mark.parametrize("scene,count", list(zip(lab.SCENES, (1, 0, 1, 1, 3, 3), strict=True)))
def test_reference_and_layout_are_reproducible(texture, scene, count):
    recipe = lab.Recipe(texture=texture, scene=scene)
    pair = lab.generate(recipe)
    repeat = lab.generate(recipe)
    assert len(pair.marks) == count and pair.marks == repeat.marks
    assert pair.specimen.size == pair.reference.size == lab.SIZE
    assert pair.specimen.mode == pair.reference.mode == "RGB"
    assert pair.specimen.tobytes() == repeat.specimen.tobytes()
    assert pair.reference.tobytes() == repeat.reference.tobytes()
    assert (pair.specimen.tobytes() != pair.reference.tobytes()) == bool(count)
    assert bool(surface_difference.build(pair.comparison)) == bool(count)
    if count:
        assert pair.comparison.offset == (0, 0)
    for mark in pair.marks:
        assert pair.specimen.crop(mark.crop).tobytes() != pair.reference.crop(mark.crop).tobytes()


def test_clean_geometry_and_shift_only_overlap():
    control = lab.generate(lab.Recipe(scene="Clean plate", dx=36, dy=-36))
    assert control.comparison.offset == (36, -36)
    diff = surface_difference.build(control.comparison)
    assert diff.view().mean < 0.01 and 0 < diff.coverage < 100
    assert np.isnan(diff.signed[:, :12]).all() and np.isnan(diff.signed[-12:]).all()
    assert len(control.marks) == 0


@pytest.mark.parametrize(
    "field,value",
    [
        ("light", 40),
        ("glare", 95),
        ("blur", 4),
        ("noise", 17),
        ("dx", -24),
        ("dy", 18),
        ("width", 1),
        ("angle", 179),
        ("length", 12),
    ],
)
def test_one_control_changes_only_specimen(field, value):
    before = lab.generate(lab.Recipe())
    after = lab.generate(replace(lab.Recipe(), **{field: value}))
    assert before.reference.tobytes() == after.reference.tobytes()
    assert before.specimen.tobytes() != after.specimen.tobytes()
    a, b = before.comparison.current.reading, after.comparison.current.reading
    if field == "noise":
        assert b.edge > a.edge
        assert after.specimen.tobytes() == lab.generate(lab.Recipe(noise=value)).specimen.tobytes()
    if field == "blur":
        assert b.edge < a.edge
    if field == "glare":
        assert b.bright > a.bright
    if field == "light":
        assert b.light > a.light
    if field in ("light", "glare", "blur", "noise"):
        assert after.marks == before.marks


def test_badly_obscured_view_has_no_difference_claim():
    pair = lab.generate(lab.Recipe(texture=lab.TEXTURES[-1], light=50, glare=100, blur=4))
    assert pair.comparison.warnings and pair.comparison.offset is None
    assert surface_difference.build(pair.comparison) is None


def test_true_endpoints_direction_location_and_rounding():
    pair = lab.generate(lab.Recipe(length=121, angle=0))
    (mark,) = pair.marks
    assert mark.length == 121
    p = ((36, 96), (157, 96))
    assert lab.check_trace(mark, p) == lab.check_trace(mark, p[::-1]) == (121, 0, 0)
    assert lab.check_trace(mark, ((36, 100), (157, 100))) == (121, 0, 4)
    assert lab.check_trace(mark, ((36, 96), (155, 96))) == (119, -2, 2)
    assert lab.check_trace(mark, ((36, 96), (160, 96))) == (124, 3, 3)
    for points in [p[:1], (p[0], p[0]), ((192, 0), (1, 1))]:
        with pytest.raises(ValueError):
            lab.check_trace(mark, points)
    with pytest.raises(ValueError):
        lab.check_trace(lab.generate(lab.Recipe(scene="Round dent")).marks[0], p)


@pytest.mark.parametrize("angle", [0, 45, 90, 135, 179])
def test_geometry_tracks_translation_and_plate_limits(angle):
    spec = lab.Recipe(angle=angle, width=9, length=144, scene="Three scratches", seed=9999)
    first = lab.generate(spec)
    shifted = lab.generate(replace(spec, dx=-36, dy=36))
    assert shifted.comparison.offset == (-36, 36)
    for a, b in zip(first.marks, shifted.marks, strict=True):
        assert tuple((x - 36, y + 36) for x, y in a.ends) == b.ends
        x, y, r, d = b.crop
        assert x >= 0 and y >= 0 and r <= lab.SIZE[0] and d <= lab.SIZE[1]
        local = tuple((u - x, v - y) for u, v in b.ends)
        assert lab.check_trace(b, local) == (dist(*b.ends), 0, 0)
        assert shifted.specimen.crop(b.crop).tobytes() == first.specimen.crop(a.crop).tobytes()
    assert abs(first.marks[0].length - spec.length) < 0.71


@pytest.mark.parametrize(
    "invalid",
    [
        dict(seed=True),
        dict(seed=10000),
        dict(scene="file.png"),
        dict(texture="unknown"),
        dict(length=145),
        dict(width=0),
        dict(angle=180),
        dict(glare=101),
        dict(light=-61),
        dict(noise=-1),
        dict(blur=float("nan")),
        dict(dx=37),
        dict(dy=-37),
    ],
)
def test_reject_out_of_bounds_settings(invalid):
    with pytest.raises(ValueError):
        lab.generate(lab.Recipe(**invalid))
