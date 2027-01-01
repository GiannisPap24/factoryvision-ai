"""Disposable split exercises. Only the six example row assignments can change."""

from dataclasses import asdict, dataclass, replace
from io import BytesIO

from PIL import Image, ImageDraw

from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import manual_store as manual

CLEAN, ITEM, CAPTURE, REPEAT, SIMILAR, RIGHTS, UNKNOWN, ONE = SCENARIOS = (
    "Separate groups",
    "Physical item in two splits",
    "Related captures in two splits",
    "Repeated image",
    "Near duplicate",
    "Missing rights record",
    "Unknown prior exposure",
    "Missing second review",
)


@dataclass(frozen=True)
class Exercise:
    prior: tuple[ds.Record, ...]
    draft: tuple[ds.Record, ...]


def _sample(n, split, item, capture, *, exposed=False, tone=0):
    image = Image.new("RGB", (128, 80), (24 + 31 * n + tone, 68 + 21 * n, 90 + 16 * n))
    region = (28, 12, 95, 55) if n % 2 else None
    if region:
        ImageDraw.Draw(image).line((31, 51, 91, 16), fill="#f3f5f8", width=3)
    buf = BytesIO()
    image.save(buf, format="PNG")
    # Discard full-size bytes immediately. No Candidate, ZIP or manifest leaves the exercise.
    return ds.candidate(
        buf.getvalue(),
        source=10 if n <= 2 else 20,
        item=item,
        capture=capture,
        review=500 + n,
        method=ds.TWO,
        split=split,
        exposure=ds.USED if exposed else ds.NEW,
        observation=manual.Observation("Scratch", "Minor")
        if region
        else manual.Observation(manual.CLEAR, "None"),
        region=region,
    ).record


def exercise(case):
    ds._check(case in SCENARIOS)
    ds._check(case != RIGHTS, "A rights record is missing. Stop before adding images.")
    prior = (_sample(1, ds.DEV, 101, 201, exposed=True), _sample(2, ds.CAL, 102, 202))
    row = _sample(5, ds.EVAL, 105, 205)
    if case == ITEM:
        row = replace(row, item=101)
    elif case == CAPTURE:
        row = replace(row, capture=202)
    elif case == REPEAT:
        row = replace(prior[0], review=505, item=105, capture=205, split=ds.EVAL, exposure=ds.NEW)
    elif case == SIMILAR:
        row = replace(_sample(2, ds.EVAL, 105, 205, tone=2), review=505)
    elif case == UNKNOWN:
        row = replace(row, exposure=ds.UNKNOWN)
    elif case == ONE:
        row = replace(row, method=ds.ONE)
    draft = (
        _sample(3, ds.CAL, 103, 203),
        _sample(4, ds.DEV, 104, 204),
        row,
        _sample(6, ds.EVAL, row.item, 206),
    )
    ds.audit(prior + draft)
    return Exercise(prior, draft)


def revision(case, draft):
    """Fingerprint a simulated second split only. Never issue a 5K receipt."""
    example = exercise(case)
    ds._check(type(draft) is tuple and len(draft) == len(example.draft))
    for source, row in zip(example.draft, draft, strict=True):
        ds._check(type(row) is ds.Record and replace(row, split=source.split) == source)
    ds._check(not ds.audit(example.prior + draft), "Resolve the group conflicts first.")

    def identifier(rows, parent):
        data = {"exercise": "synthetic-split", "parent": parent, "rows": [asdict(r) for r in rows]}
        return "practice-" + ds._digest(ds._serialize(data))

    return identifier(draft, identifier(example.prior, None))
