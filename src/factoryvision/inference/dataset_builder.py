"""Bounded, local dataset proposals. There is no model, store or training path."""

import hashlib
import io
import json
from dataclasses import asdict, dataclass, field
from datetime import UTC, date, datetime, timedelta
from functools import cache
from zipfile import ZipFile

from PIL import Image

from factoryvision.domain import resolution
from factoryvision.inference import dataset_examples, resolution_example, training_examples, uploads
from factoryvision.inference import inspection_access as access
from factoryvision.inference import manual_store as manual
from factoryvision.inference.probe_accounts import valid_alias

FORMAT = "fv-proposal-v1"
DEV, CAL, EVAL = SPLITS = ("Development", "Calibration", "Independent evaluation candidate")
NEW, USED, UNKNOWN, TEST = EXPOSURE = (
    "Documented unexposed",
    "Development exposure",
    "Unknown",
    "Historical test",
)
ONE, TWO = REVIEWS = ("Single review", "Two agreeing reviews")
DAYS = (30, 90, 180)
MAX_ITEMS, MAX_LEDGER = 12, 240
MAX_TOTAL = 32 * 1024**2
MAX_MANIFEST = 512 * 1024


class Rejected(ValueError):
    """Fixed messages only. Never echo uploaded content."""


def _check(ok, message="Invalid dataset record. Check the original manifest and fields."):
    if not ok:
        raise Rejected(message)


def _today():
    return datetime.now(UTC).date()


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _serialize(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def _number(value):
    return type(value) is int and 1 <= value <= 999999999


def _hex(value, size=64):
    return type(value) is str and len(value) == size and all(c in "0123456789abcdef" for c in value)


@dataclass(frozen=True)
class Record:
    source: int
    item: int
    capture: int
    review: int
    method: str
    split: str
    exposure: str
    defect: str
    severity: str
    region: tuple[int, int, int, int] | None
    width: int
    height: int
    original: str
    pixels: str
    png: str
    preview: str = field(repr=False)


@dataclass(frozen=True)
class Candidate:
    record: Record
    image: bytes = field(repr=False)


@dataclass(frozen=True)
class Issue:
    earlier: int
    later: int
    reason: str


@dataclass(frozen=True)
class Proposal:
    version: str
    revision: int
    deadline: str
    manifest: bytes = field(repr=False)
    archive: bytes = field(repr=False)


def _dimensions(w, h):
    _check(
        resolution.fits(w, h, uploads.MAX_SIDE),
        "Use an image of at least 64 px per side and at most 2.5 MP.",
    )


def _exposure_allowed(row, split):
    return row.exposure == NEW or (row.exposure == USED and split == DEV)


def eligible_split(row, split):
    """Split restrictions shared by validation and the group planner."""
    return (
        split in SPLITS and _exposure_allowed(row, split) and (split != EVAL or row.method == TWO)
    )


def _validate(row, protected):
    _check(type(row) is Record)
    _check(
        all(_number(x) for x in (row.source, row.item, row.capture, row.review)),
        "Enter positive source, item, capture and review codes.",
    )
    _check(row.method in REVIEWS and row.split in SPLITS)
    _check(
        _exposure_allowed(row, row.split),
        "Prior exposure is unresolved or incompatible. Historical test inputs are excluded.",
    )
    _check(
        eligible_split(row, row.split),
        "Evaluation candidates require two agreeing reviews.",
    )
    _check(
        row.defect in manual.DEFECTS
        and row.defect != manual.UNCERTAIN
        and (
            row.severity == "None"
            if row.defect == manual.CLEAR
            else row.severity in manual.SEVERITIES[:-1]
        ),
        "Resolve the label and severity before adding this image.",
    )
    _dimensions(row.width, row.height)
    if row.defect == manual.CLEAR:
        _check(row.region is None, "A clear observation applies to the whole image.")
    else:
        _check(
            type(row.region) is tuple
            and len(row.region) == 4
            and all(type(n) is int for n in row.region)
        )
        left, top, right, bottom = row.region
        _check(
            0 <= left < right <= row.width and 0 <= top < bottom <= row.height,
            "Choose a non-empty region inside the image.",
        )
    _check(all(_hex(v) for v in (row.original, row.pixels, row.png)) and _hex(row.preview, 384))
    if (row.width, row.height) in resolution_example.RESTRICTED_SIZES:
        _check(
            row.pixels not in _resolution_pixels(),
            "Generated resolution examples are excluded from study proposals.",
        )
    # Pixel digests already include dimensions. A separate size allowlist can
    # silently bypass this guard when a new practice format is introduced.
    _check(
        row.pixels not in _practice_pixels(),
        "Generated bulk practice images are excluded from study proposals.",
    )
    _check(
        row.original not in protected[0]
        and row.png not in protected[0]
        and row.pixels not in protected[1],
        "A known protected input is excluded.",
    )


def _features(image):
    prefix = f"RGB:{image.width}:{image.height}:".encode()
    return _digest(prefix + image.tobytes()), image.resize(
        (8, 8), Image.Resampling.BOX
    ).tobytes().hex()


@cache
def _resolution_pixels():
    return frozenset(_features(image)[0] for image in resolution_example.protected_views())


@cache
def _practice_pixels():
    """Only fixed local examples enter this cache. Never retain uploaded data."""
    return frozenset(
        _features(uploads.decode_upload(dataset_examples.render(sample.number)))[0]
        for sample in dataset_examples.SAMPLES
    ).union(
        (_features(image)[0] for image in dataset_examples.leakage_probes().values()),
        (_features(image)[0] for image in training_examples.protected_views()),
    )


def candidate(
    payload, *, source, item, capture, review, method, split, exposure, observation, region
):
    image = uploads.decode_upload(payload)
    _dimensions(*image.size)
    _check(type(observation) is manual.Observation)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    data = buffer.getvalue()
    pixels, preview = _features(image)
    row = Record(
        source,
        item,
        capture,
        review,
        method,
        split,
        exposure,
        observation.defect,
        observation.severity,
        region,
        *image.size,
        _digest(payload),
        pixels,
        _digest(data),
        preview,
    )
    _validate(row, uploads.protected_hashes())
    return Candidate(row, data)


def audit(records):
    """Rows are one-based in the cumulative manifest, including prior versions."""
    _check(len(records) <= MAX_LEDGER, "The cumulative limit is 240 images.")
    samples = []
    protected = uploads.protected_hashes()
    issues = []
    for i, current in enumerate(records):
        _validate(current, protected)
        sample = bytes.fromhex(current.preview)
        for j, earlier in enumerate(records[:i]):

            def flag(reason, earlier_number=j + 1, current_number=i + 1):
                issues.append(Issue(earlier_number, current_number, reason))

            if (
                current.pixels == earlier.pixels
                or current.original in (earlier.original, earlier.png)
                or current.png in (earlier.original, earlier.png)
            ):
                flag("Duplicate image")
            elif sum(abs(a - b) for a, b in zip(sample, samples[j], strict=True)) <= 4 * len(
                sample
            ):
                flag("Similar appearance · check for duplicate")
            if current.split != earlier.split:
                if current.item == earlier.item:
                    flag("Physical item crosses splits")
                if current.capture == earlier.capture:
                    flag("Capture group crosses splits")
            if current.review == earlier.review:
                flag("Review record reused")
        samples.append(sample)
    return tuple(issues)


def _ledger(payload):
    if payload is None:
        return [], ()
    _check(type(payload) is bytes and 0 < len(payload) <= MAX_MANIFEST)
    try:
        chain = json.loads(payload.decode("ascii"))
        _check(
            type(chain) is list and 1 <= len(chain) <= MAX_LEDGER and _serialize(chain) == payload
        )
        rows = []
        parent = None
        last = None
        now = _today()
        for revision, part in enumerate(chain, 1):
            _check(
                type(part) is dict
                and set(part)
                == {
                    "format",
                    "study",
                    "revision",
                    "parent",
                    "version",
                    "created",
                    "deadline",
                    "rights",
                    "rights_confirmed",
                    "retention_confirmed",
                    "approved_by",
                    "images",
                }
            )
            _check(
                part["format"] == FORMAT
                and _number(part["revision"])
                and part["revision"] == revision
            )
            _check(
                _number(part["study"])
                and part["study"] == chain[0]["study"]
                and _number(part["rights"])
            )
            _check(part["rights_confirmed"] is True and part["retention_confirmed"] is True)
            _check(part["approved_by"] is None or valid_alias(part["approved_by"]))
            day = date.fromisoformat(part["created"])
            deadline = date.fromisoformat(part["deadline"])
            _check((last or day) <= day <= now and day.isoformat() == part["created"])
            _check((deadline - day).days in DAYS and deadline.isoformat() == part["deadline"])
            _check(
                now < deadline,
                "A retention deadline has passed. Stop and consult the data custodian.",
            )
            last = day
            _check(part["parent"] == parent)
            parent = _digest(_serialize({k: v for k, v in part.items() if k != "version"}))
            _check(part["version"] == parent)
            group = part["images"]
            _check(
                type(group) is list
                and 1 <= len(group) <= MAX_ITEMS
                and len(rows) + len(group) <= MAX_LEDGER
            )
            for record in group:
                _check(
                    type(record) is dict
                    and (record["region"] is None or type(record["region"]) is list)
                )
                row = Record(**record)
                if row.region is not None:
                    row = Record(**{**record, "region": tuple(row.region)})
                rows.append(row)
        _check(not audit(rows), "Unresolved conflicts in the supplied manifest.")
        return chain, tuple(rows)
    except Rejected:
        raise
    except (ValueError, TypeError, KeyError, RecursionError, OverflowError):
        raise Rejected("Invalid manifest. Use an original JSON proposal manifest.") from None


def previous(payload, study):
    chain, rows = _ledger(payload)
    _check(
        not chain or chain[0]["study"] == study, "Study code differs from the previous manifest."
    )
    return rows


def build(root, items, *, study, rights, days, prior, authorized, retain, approved):
    """Create an in-memory delta plus a cumulative ledger after explicit approvals."""
    access.require(root, "export", "dataset-proposal")
    _check(
        authorized is True and retain is True and approved is True,
        "Confirm use, retention and review of this version separately.",
    )
    _check(_number(study) and _number(rights) and type(days) is int and days in DAYS)
    _check(
        type(items) is tuple and 1 <= len(items) <= MAX_ITEMS, "Add between 1 and 12 new images."
    )
    _check(all(type(c) is Candidate and type(c.image) is bytes for c in items))
    _check(sum(len(c.image) for c in items) <= MAX_TOTAL, "Keep normalized images within 32 MiB.")
    chain, rows = _ledger(prior)
    _check(
        not chain or chain[0]["study"] == study, "Study code differs from the previous manifest."
    )
    _check(not audit(rows + tuple(c.record for c in items)), "Resolve all conflicts before export.")
    for c in items:
        _check(_digest(c.image) == c.record.png)
        image = uploads.decode_upload(c.image)
        _check(
            image.size == (c.record.width, c.record.height)
            and _features(image) == (c.record.pixels, c.record.preview)
        )
        # Never pass metadata-bearing PNGs through the export boundary.
        clean = io.BytesIO()
        image.save(clean, format="PNG")
        _check(clean.getvalue() == c.image)
    now = _today()
    part = dict(
        format=FORMAT,
        study=study,
        revision=len(chain) + 1,
        parent=chain[-1]["version"] if chain else None,
        created=now.isoformat(),
        deadline=(now + timedelta(days=days)).isoformat(),
        rights=rights,
        rights_confirmed=True,
        retention_confirmed=True,
        approved_by=access.actor(),
        images=[asdict(c.record) for c in items],
    )
    part["version"] = _digest(_serialize(part))
    chain.append(part)
    manifest = _serialize(chain)
    _check(len(manifest) <= MAX_MANIFEST)
    deadline = min(x["deadline"] for x in chain)
    _check(_today().isoformat() < deadline)
    buffer = io.BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("manifest.json", manifest)
        for c in items:
            archive.writestr(f"images/{c.record.png}.png", c.image)
    access.require(root, "export", "dataset-proposal")
    return Proposal(part["version"], len(chain), deadline, manifest, buffer.getvalue())


def delivery(root, proposal, *, manifest=False):
    """Late authorization also covers enrollment of an initially unprotected station."""
    data = proposal.manifest if manifest else proposal.archive
    deliver = access.download(data)

    def serve():
        if _today().isoformat() >= proposal.deadline:
            return b""
        if callable(deliver):
            return deliver()
        return b"" if access.protected(root) else data

    return serve
