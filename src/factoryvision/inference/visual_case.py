"""Visual case projection. No source pixels outside the reviewed crop are archived."""

import hashlib
import io
import json
import math
from dataclasses import asdict, dataclass, field

import numpy as np
from PIL import Image, ImageStat

from factoryvision.inference import review

SIDE = 64
MAX_CROP = 256
SOURCES = ("Upload", "Camera", "Compare", "Batch")
FOLLOW_UP = "Needs further review"
TAGS = ("Observed defect", "Observed normal", "Suspected false alarm", "Suspected miss", FOLLOW_UP)


class InvalidCase(ValueError):
    def __init__(self):
        super().__init__("Check the result, saved review, region and anonymous group numbers.")


def require(ok):
    if not ok:
        raise InvalidCase()


def validate_box(box):
    require(len(box) == 4 and all(type(n) is int and 0 <= n <= 100 for n in box))
    x, y, r, b = box
    require(0 < r - x <= 75 and 0 < b - y <= 75)


def compact_map(spatial):
    """Fixed frame coordinates. Relative intensities only, independent of display colours."""
    require(
        spatial.ndim == 2 and spatial.size and np.isfinite(spatial).all() and spatial.min() >= 0
    )
    maximum = float(spatial.max())
    if not maximum:
        return bytes(SIDE * SIDE)
    reduced = Image.fromarray(spatial.astype(np.float32, copy=False)).resize(
        (SIDE, SIDE), Image.Resampling.BILINEAR
    )
    return np.rint(np.clip(np.asarray(reduced) / maximum, 0, 1) * 255).astype(np.uint8).tobytes()


def map_image(grid, size):
    """Restore the aspect ratio for display, without blending original image pixels."""
    scale = MAX_CROP / max(size)
    shape = tuple(max(1, round(n * scale)) for n in size)
    return Image.frombytes("L", (SIDE, SIDE), grid).resize(shape, Image.Resampling.BILINEAR)


def tags(decision, flag):
    if decision == review.Decision.NOT_REVIEWED:
        return ()
    if decision == review.Decision.NEEDS_FURTHER_REVIEW:
        return (FOLLOW_UP,)
    if flag is None:
        return (*TAGS[:2], "Unclassified observation")
    if decision == review.Decision.DISAGREES_WITH_RESULT:
        return (TAGS[2] if flag else TAGS[3], "Unclassified observation")
    return (TAGS[0] if flag else TAGS[1], "Unclassified observation")


@dataclass(frozen=True)
class Info:
    evidence: review.Evidence
    decision: str
    reviewed: str
    revision: int
    tag: str
    part: int
    setup: int
    source: str
    frame: tuple[int, int]
    map_size: tuple[int, int]
    box: tuple[int, int, int, int]
    crop_size: tuple[int, int]
    brightness: float
    ceiling: float

    @property
    def key(self):
        e = self.evidence
        return hashlib.sha256(f"{e.inspection_id}|{e.image_id}|{e.model_id}".encode()).hexdigest()

    def to_json(self):
        e = self.evidence
        require(type(e) is review.Evidence and e.origin == "research_inference")
        e.validate()
        require(type(self.revision) is int and 1 <= self.revision <= review.MAX_REVISIONS)
        review.timestamp_valid(self.reviewed)
        require(self.tag in tags(review.Decision(self.decision), e.research_flag))
        require(all(type(n) is int and 1 <= n <= 999999 for n in (self.part, self.setup)))
        require(self.source in SOURCES)
        for size, limit in ((self.frame, 4096), (self.map_size, 4096), (self.crop_size, MAX_CROP)):
            require(len(size) == 2 and all(type(v) is int and 1 <= v <= limit for v in size))
        validate_box(self.box)
        require(
            all(
                type(v) in (float, int) and math.isfinite(v) and v >= 0
                for v in (self.brightness, self.ceiling)
            )
        )
        require(self.brightness <= 255)
        return json.dumps(asdict(self), allow_nan=False, sort_keys=True, separators=(",", ":"))

    @classmethod
    def decode(cls, text):
        data = json.loads(text)
        data["evidence"] = review.Evidence(**data["evidence"])
        for name in ("box", "frame", "map_size", "crop_size"):
            data[name] = tuple(data[name])
        value = cls(**data)
        require(value.to_json() == text)
        return value


@dataclass(frozen=True)
class Visual:
    info: Info
    grid: bytes = field(repr=False)
    crop: bytes | None = field(repr=False)

    def validate(self):
        require(
            type(self.info) is Info and type(self.grid) is bytes and len(self.grid) == SIDE * SIDE
        )
        self.info.to_json()
        if self.crop is not None:
            require(
                type(self.crop) is bytes and len(self.crop) == 3 * math.prod(self.info.crop_size)
            )

    def thumbnail(self):
        if self.crop is None:
            return None
        return Image.frombytes("RGB", self.info.crop_size, self.crop)


@dataclass(frozen=True)
class Region:
    """Transient projection shared by Inspect and the explicit archive preview."""

    frame: tuple[int, int]
    map_size: tuple[int, int]
    grid: bytes = field(repr=False)
    ceiling: float
    crop: Image.Image = field(repr=False)


def project(e, source, result, box):
    require(type(e) is review.Evidence and e.origin == "research_inference")
    e.validate()
    require(source in SOURCES)
    require(
        (result.score, result.threshold, result.above_threshold, result.artifact_sha256)
        == (e.score, e.threshold, e.research_flag, e.artifact_sha256)
    )
    validate_box(box)
    if source == "Batch":
        require(result.status == "inspected" and result.image_id == e.image_id)
        detail = result.detail
        require(detail is not None and detail.frame_peak is not None)
        frame = detail.frame_peak.image_size
        map_size = detail.frame_peak.map_size
        grid, ceiling = detail.grid, detail.ceiling
        with Image.open(io.BytesIO(detail.original), formats=("PNG",)) as preview:
            image = preview.convert("RGB")
    else:
        require(result.model_id == e.model_id and e.image_id == "Image 001")
        image = Image.fromarray(result.original)
        frame = image.size
        map_size = result.spatial.shape[::-1]
        grid = compact_map(result.spatial)
        ceiling = float(result.spatial.max())
    coords = tuple(round(n * size / 100) for n, size in zip(box, image.size * 2, strict=True))
    x, y, r, b = coords
    require(image.mode == "RGB" and 0 < r - x < image.width and 0 < b - y < image.height)
    crop = image.crop(coords)
    crop.thumbnail((MAX_CROP, MAX_CROP), Image.Resampling.BILINEAR)
    require(type(grid) is bytes and len(grid) == SIDE * SIDE)
    return Region(frame, map_size, grid, ceiling, crop)


def prepare(record, source, result, *, box, tag, part, setup):
    """Create the exact preview for an explicit save. The review note never leaves the session."""
    require(type(record) is review.ReviewRecord)
    record.validate()
    e = record.evidence
    require(tag in tags(record.decision, e.research_flag))
    region = project(e, source, result, box)
    brightness = ImageStat.Stat(region.crop.convert("L")).mean[0]
    info = Info(
        e,
        record.decision.value,
        record.reviewed_at_utc,
        len(record.history),
        tag,
        part,
        setup,
        source,
        region.frame,
        region.map_size,
        tuple(box),
        region.crop.size,
        brightness,
        region.ceiling,
    )
    visual = Visual(info, region.grid, region.crop.tobytes())
    visual.validate()
    return visual
