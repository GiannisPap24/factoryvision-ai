"""Closed synthetic catalogue shared by bulk practice and the study exclusion check."""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageDraw

SIZE = (320, 192)
CROP = (51, 40, 243, 152)
CROP_SIZE = (CROP[2] - CROP[0], CROP[3] - CROP[1])


@dataclass(frozen=True)
class Sample:
    number: int
    source: int
    parent: int
    view: int

    @property
    def code(self):
        return f"FV-{self.number:02d}"


# Each six-file set represents four parents across two fictional sources.
# A second view shares the parent. Neither names nor user fields assign identity.
SAMPLES = tuple(
    Sample(3 * group + index, source, 1001 + 2 * group + offset, view)
    for group, source in enumerate((101, 102, 101, 102))
    for index, (offset, view) in enumerate(((0, 1), (0, 2), (1, 1)), 1)
)


def validate_selection(samples):
    """Keep practice reports on distinct catalogue entries, including exact field types."""
    if type(samples) is not tuple or not 1 <= len(samples) <= len(SAMPLES):
        raise ValueError("Invalid practice selection.")
    for sample in samples:
        if (
            type(sample) is not Sample
            or any(
                type(v) is not int
                for v in (sample.number, sample.source, sample.parent, sample.view)
            )
            or sample not in SAMPLES
        ):
            raise ValueError("Unknown generated view.")
    if len(set(samples)) != len(samples):
        raise ValueError("Repeated practice view.")


def render(n, *, compression=9, size=SIZE):
    """Generate the only inputs the rehearsal may decode."""
    image = Image.new("RGB", size, "#142231")
    draw = ImageDraw.Draw(image)
    for y in range(16, 176):
        tone = 133 + ((y * 17 + 3 * n) % 9) + (y // 5)
        draw.line((16, y, 303, y), fill=(tone, tone + 6, tone + 12))
    for x in (34, 285):
        draw.ellipse((x - 6, 90, x + 6, 102), fill="#263544", outline="#e1e9ee")
    # Abstract patterns, deliberately without labels or physical calibration.
    offset = 48 + n * 10
    draw.line((offset, 55 + n, offset + 67, 143 - n), fill="#455565", width=2)
    draw.line((offset + 2, 55 + n, offset + 69, 143 - n), fill="#f3f5f7")
    buffer = BytesIO()
    if n % 2:
        image.save(buffer, "PNG", compress_level=compression)
    else:
        image.save(buffer, "JPEG", quality=94)
    return buffer.getvalue()


def leakage_copy():
    """Keep the copy distinct from the original and the level-0 bulk diagnostic."""
    return render(3, compression=6)


def leakage_probes():
    """Four extra gallery views, outside the bulk picker and annotation sheet."""
    with Image.open(BytesIO(render(5))) as original:
        crop = original.crop(CROP)
    with Image.open(BytesIO(render(7))) as original:
        brighter = original.point(lambda value: min(255, value + 7))
    with (
        Image.open(BytesIO(leakage_copy())) as copy,
        Image.open(BytesIO(render(16))) as other_face,
    ):
        return {
            "CP-03": copy.copy(),
            "CR-05": crop,
            "LT-07": brighter,
            "RV-10": other_face.copy(),
        }
