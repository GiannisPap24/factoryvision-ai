"""5K.2.4–5. Strict source vocabularies and normalized YOLO box conversion."""

import re
from decimal import Context, Decimal, localcontext

from factoryvision.domain import label_harmonization as families
from factoryvision.domain import resolution, training_sources

VERSION = "1.0.0"
MAX_BOXES = 256
_COORD = re.compile(r"(?:[01]|0?\.[0-9]{1,9}|1\.0{1,9})")
# The order and spelling are part of the development contract. The original
# class is retained even when several classes have a common review family.
_CLASSES = {
    training_sources.CR7: {
        "0": ("Inclusion", families.OTHER),
        "1": ("Dents", families.OTHER),
        "2": ("Oil Spots", families.IMPURITY),
        "3": ("Pits", families.OTHER),
        "4": ("Punching", families.OTHER),
        "5": ("Linear", families.SCRATCH),
        "6": ("Macular", families.OTHER),
    },
    training_sources.SYNTH: {
        "Normal": ("Normal", families.CLEAR),
        "Scratch": ("Scratch", families.SCRATCH),
        "Crack": ("Crack", families.OTHER),
        "Rust": ("Rust", families.OTHER),
        "Hole": ("Hole", families.OTHER),
    },
}


class AnnotationError(ValueError):
    """Fixed public reason codes only."""


def vocabulary(source):
    if type(source) is not str or source not in _CLASSES:
        raise ValueError("Unsupported vocabulary.")
    return {
        "version": VERSION,
        "source": source,
        "release": training_sources.record(source).release,
        "task": "detection" if source == training_sources.CR7 else "classification",
        "classes": {
            code: {"name": name, "family": family}
            for code, (name, family) in _CLASSES[source].items()
        },
    }


def _label(source, code):
    rules = _CLASSES[source]
    if code not in rules:
        alias = code.casefold() in {name.casefold() for name, _ in rules.values()}
        if source == training_sources.CR7 and code.isascii() and code.isdigit():
            alias = code.lstrip("0") in rules or not code.lstrip("0")
        raise AnnotationError("alias" if alias else "unknown_class")
    name, family = rules[code]
    return {"code": code, "name": name, "family": family}


def _decimal(value):
    return format(value.normalize(), "f")


def _box(line, width, height):
    fields = line.split()
    if len(fields) != 5 or any(not _COORD.fullmatch(s) for s in fields[1:]):
        raise AnnotationError("bad_format")
    label = _label(training_sources.CR7, fields[0])
    # Exact decimal edges. No clipping or rounding to a containing pixel.
    with localcontext(Context(prec=32)):
        x, y, w, h = coords = tuple(map(Decimal, fields[1:]))
        left, right = (x - w / 2) * width, (x + w / 2) * width
        top, bottom = (y - h / 2) * height, (y + h / 2) * height
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise AnnotationError("bounds")
        recovered = (
            (left + right) / (2 * width),
            (top + bottom) / (2 * height),
            (right - left) / width,
            (bottom - top) / height,
        )
        if recovered != coords:
            raise AnnotationError("round_trip")
        return {
            **label,
            "xyxy": list(map(_decimal, (left, top, right, bottom))),
            "yolo": " ".join((fields[0], *map(_decimal, recovered))),
        }


def review(source, raw, width, height):
    """Review one paired label. A bad line holds the complete image."""
    if (
        type(source) is not str
        or source not in _CLASSES
        or not resolution.fits(width, height, 4096)
    ):
        raise ValueError("Invalid input profile.")
    records = []
    issues = []
    if (
        type(raw) is not str
        or len(raw) > 32768
        or not raw.isascii()
        or any(not (" " <= c <= "~" or c in "\r\n\t") for c in raw)
    ):
        issues.append("bad_format")
    else:
        lines = raw.splitlines()
        if not lines or len(lines) > MAX_BOXES:
            issues.append("missing_label" if not lines else "too_many")
        else:
            seen = set()
            for line in lines:
                try:
                    if source == training_sources.CR7:
                        record = _box(line, width, height)
                        identity = tuple(record["xyxy"])
                    else:
                        record = _label(source, line)
                        identity = record["code"]
                    if identity in seen:
                        issues.append("duplicate")
                    seen.add(identity)
                    records.append(record)
                except AnnotationError as exc:
                    issues.append(str(exc))
    codes = {entry["code"] for entry in records}
    if issues:
        category = families.UNKNOWN
    elif len(codes) > 1:
        category = families.MIXED
        issues.append("conflict" if "Normal" in codes else "mixed")
    else:
        category = records[0]["family"]
    return {
        "category": category,
        "annotations": records,
        "issues": list(dict.fromkeys(issues)),
        "scratch_negative": None,
        "part_decision": None,
    }
