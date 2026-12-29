"""Descriptive pre-shift checks. Cards carry only readings and controlled setup fields."""

import hashlib
import json
from dataclasses import asdict, dataclass
from math import isfinite

from PIL import Image, ImageStat

from factoryvision.inference import inspection_access as access
from factoryvision.inference.input_quality import edge_contrast_rms
from factoryvision.inference.uploads import MAX_PIXELS, MAX_SIDE

MODES = ("Unknown", "Automatic", "Manual")
MAX_SEQUENCE = 99999999
MAX_CARD = 4096


def _check(valid):
    if not valid:
        raise ValueError("Check the shift card, setup number and capture details.")


def _number(value, maximum=MAX_SEQUENCE):
    return type(value) is int and 1 <= value <= maximum


@dataclass(frozen=True)
class Reading:
    shift: int
    box: tuple[int, int, int, int]
    exposure: str
    focus: str
    brightness: float
    edge: float
    background: float
    spread: float

    def __post_init__(self):
        _check(_number(self.shift))
        _check(type(self.box) is tuple and len(self.box) == 4)
        _check(all(_number(x, 99) for x in self.box))
        left, top, right, bottom = self.box
        _check(right - left >= 5 and bottom - top >= 5)
        _check(self.exposure in MODES and self.focus in MODES)
        for value in (self.brightness, self.edge, self.background, self.spread):
            _check(type(value) is float and isfinite(value) and 0 <= value <= 255)

    @property
    def placement(self):
        x, y, r, b = self.box
        return ((x + r) / 2, (y + b) / 2, r - x, b - y)


@dataclass(frozen=True)
class Card:
    setup: int
    category: str
    source: str
    width: int
    height: int
    reference: Reading
    previous: Reading | None = None

    def __post_init__(self):
        _check(_number(self.setup))
        _check(self.category in ("cashew", "metalparts", "manual"))
        _check(self.source in ("Upload", "Camera"))
        _check(_number(self.width, MAX_SIDE) and _number(self.height, MAX_SIDE))
        _check(min(self.width, self.height) >= 64 and self.width * self.height <= MAX_PIXELS)
        _check(type(self.reference) is Reading)
        if self.previous is not None:
            _check(type(self.previous) is Reading and self.reference.shift < self.previous.shift)

    def advance(self, current):
        _check(type(current) is Card)
        if (self.setup, self.category, self.source, self.width, self.height) != (
            current.setup,
            current.category,
            current.source,
            current.width,
            current.height,
        ):
            raise ValueError(
                "Match setup number, inspection category, input source and dimensions."
            )
        if current.reference.shift != (self.previous or self.reference).shift + 1:
            raise ValueError("Use the next consecutive shift number and the last issued card.")
        return Card(
            self.setup,
            self.category,
            self.source,
            self.width,
            self.height,
            self.reference,
            current.reference,
        )


def measure(image, category, source, setup, shift, box, exposure, focus):
    """The operator marks the part. Measure the surrounding area independently."""
    _check(isinstance(image, Image.Image) and image.mode == "RGB")
    Reading(shift, box, exposure, focus, 0.0, 0.0, 0.0, 0.0)
    _check(
        min(image.size) >= 64
        and max(image.size) <= MAX_SIDE
        and image.width * image.height <= MAX_PIXELS
    )
    region = tuple(round(length * p / 100) for length, p in zip(image.size * 2, box, strict=True))
    with (
        image.convert("L") as gray,
        gray.crop(region) as part,
        Image.new("L", image.size, 255) as mask,
    ):
        mask.paste(0, region)
        outside = ImageStat.Stat(gray, mask)
        reading = Reading(
            shift,
            box,
            exposure,
            focus,
            ImageStat.Stat(part).mean[0],
            edge_contrast_rms(part),
            outside.mean[0],
            outside.stddev[0],
        )
    return Card(setup, category, source, *image.size, reading)


def _json(obj):
    return json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")).encode("ascii")


def _encode(card):
    fields = asdict(card)
    return _json(
        {
            "schema": "fv-shift-v1",
            "readings": fields,
            "checksum": hashlib.sha256(_json(fields)).hexdigest(),
        }
    )


def issue(card, *, approved):
    _check(type(card) is Card and approved is True)
    access.session_action("export", "shift-check")
    return _encode(card)


def load(payload):
    """Reject noncanonical JSON, unknown fields, duplicates and accidental edits."""
    try:
        _check(type(payload) is bytes and 0 < len(payload) <= MAX_CARD)
        fields = json.loads(payload.decode("ascii"))["readings"]
        for field in ("reference", "previous"):
            row = fields[field]
            if row is not None:
                row["box"] = tuple(row["box"])
                fields[field] = Reading(**row)
        card = Card(**fields)
        _check(_encode(card) == payload)
        return card
    except (ValueError, TypeError, KeyError, IndexError, OverflowError, RecursionError):
        raise ValueError(
            "Invalid shift card. Use the original private JSON from Inspect."
        ) from None
