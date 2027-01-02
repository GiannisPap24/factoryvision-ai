"""Bounded rehearsal with locally generated files only. No proposal or storage path."""

from collections import Counter
from dataclasses import dataclass, field, replace
from io import BytesIO
from zipfile import ZipFile, ZipInfo

from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import uploads
from factoryvision.inference.dataset_examples import SAMPLES, Sample, render

FIRST, SECOND, MIXED = EXAMPLES = (
    "First six files",
    "Next six files",
    "Batch with errors",
)
INVALID = "Empty or invalid file"
TOO_LARGE = "File exceeds 8 MiB"
UNKNOWN = "Outside the generated set"
SIZE = "Outside the permitted image dimensions"
REJECTED = "Image failed the protected input or decoding checks"
DUPLICATE = "Repeated in this batch"
PREVIOUS = "Already in this session"
READY = "Ready for practice"
COUNT = "Select between 1 and 12 generated images."
HISTORY = "This batch would exceed the 240-image session limit."
TOTAL = "The selected files exceed 32 MiB."
NORMALIZED = "Normalized images exceed 32 MiB."
BLOCKED = "Batch blocked. No rows were added."


def example(case):
    if case == MIXED:
        return (
            render(2),
            render(3),
            render(3, compression=0),
            b"",
            render(13),
            render(15, size=(48, 48)),
        )
    ds._check(case in (FIRST, SECOND))
    group = SAMPLES[:6] if case == FIRST else SAMPLES[6:]
    return tuple(render(s.number) for s in group)


def example_zip():
    """Output only. Never open an uploaded archive or trust an uploaded path."""
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        for sample in SAMPLES:
            suffix = "png" if sample.number % 2 else "jpg"
            archive.writestr(ZipInfo(f"{sample.code}.{suffix}"), render(sample.number))
    return buffer.getvalue()


@dataclass(frozen=True)
class Entry:
    sample: Sample
    width: int
    height: int
    pixels: str = field(repr=False)


@dataclass(frozen=True)
class Row:
    reason: str
    entry: Entry | None = None


@dataclass(frozen=True)
class Preview:
    rows: tuple[Row, ...]
    limit: str | None

    @property
    def ready(self):
        return not self.limit and bool(self.rows) and all(row.reason == READY for row in self.rows)


def check_budget(sizes, previous_count):
    """Check declared lengths before reading uploads. Recheck actual bytes in preview."""
    ds._check(1 <= len(sizes) <= ds.MAX_ITEMS, COUNT)
    ds._check(previous_count + len(sizes) <= ds.MAX_LEDGER, HISTORY)
    ds._check(all(type(n) is int and n >= 0 for n in sizes))
    ds._check(sum(sizes) <= ds.MAX_TOTAL, TOTAL)


def _inspect(data, catalog, protected):
    if type(data) is not bytes or not data:
        return Row(INVALID), 0
    if len(data) > uploads.MAX_BYTES:
        return Row(TOO_LARGE), 0
    sample = catalog.get(data)
    if sample is None:
        return Row(UNKNOWN), 0
    try:
        image = uploads.decode_upload(data)
        ds._dimensions(*image.size)
    except uploads.InputRejected:
        return Row(REJECTED), 0
    except ds.Rejected:
        return Row(SIZE), 0
    pixels, _ = ds._features(image)
    output = BytesIO()
    image.save(output, "PNG")
    normalized = output.getvalue()
    if ds._digest(normalized) in protected:
        return Row(REJECTED), 0
    return Row(READY, Entry(sample, *image.size, pixels)), len(normalized)


def preview(payloads, previous=()):
    """Inspect one entire selection. Keep the metadata private to this rehearsal."""
    ds._check(type(payloads) is tuple and type(previous) is tuple)
    ds._check(1 <= len(payloads) <= ds.MAX_ITEMS, COUNT)
    check_budget([len(p) if type(p) is bytes else 0 for p in payloads], len(previous))
    ds._check(all(type(item) is Entry and item.sample in SAMPLES for item in previous))
    catalog = {render(sample.number): sample for sample in SAMPLES}
    # Two fixed diagnostic fixtures exercise real normalization and dimension checks.
    catalog[render(3, compression=0)] = SAMPLES[2]
    catalog[render(15, size=(48, 48))] = Sample(15, 103, 1010, 1)
    protected, _ = uploads.protected_hashes()
    rows = []
    total = 0
    for data in payloads:
        row, size = _inspect(data, catalog, protected)
        rows.append(row)
        total += size
    seen = {entry.pixels for entry in previous}
    counts = Counter(row.entry.pixels for row in rows if row.entry)
    for i, row in enumerate(rows):
        if row.entry and row.entry.pixels in seen:
            rows[i] = replace(row, reason=PREVIOUS)
        elif row.entry and counts[row.entry.pixels] > 1:
            rows[i] = replace(row, reason=DUPLICATE)
    return Preview(tuple(rows), NORMALIZED if total > ds.MAX_TOTAL else None)


def import_session(payloads, previous=()):
    """Recheck the current bytes at confirmation. Commit only a whole immutable tuple."""
    result = preview(payloads, previous)
    ds._check(result.ready, BLOCKED)
    return previous + tuple(row.entry for row in result.rows)
