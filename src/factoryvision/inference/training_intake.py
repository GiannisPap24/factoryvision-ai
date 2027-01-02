"""One development inventory at a time. Never read a release, path or label file."""

import json
import re
from collections import Counter

from PIL import Image

from factoryvision.domain import leakage, resolution
from factoryvision.domain import training_sources as sources
from factoryvision.inference import dataset_builder, dataset_examples, dataset_leakage, uploads

SCHEMA = "fv-training-inventory-v1"
MAX_BYTES = 8 * 1024**2
CASES = ("grouped", "crossing", "quality")
_ROLES = ("train", "validation", "unassigned")
_LINKS = ("parent", "session", "similarity", "pixels")
_FIELDS = {"id", "role", "width", "height", "luma_span", *_LINKS}
_HEX = re.compile("[0-9a-f]{64}")


def _require(ok):
    if not ok:
        raise ValueError("Invalid training inventory.")


def _number(value):
    return type(value) is int and 0 < value < 1_000_000_000


def _digest(value):
    return type(value) is str and _HEX.fullmatch(value) is not None


def _unique(pairs):
    record = dict(pairs)
    _require(len(record) == len(pairs))
    return record


def dimensions_ok(row, release):
    pair = row["width"], row["height"]
    return resolution.fits(*pair, uploads.MAX_SIDE) and (
        release != sources.SYNTH or pair == (256, 256)
    )


def _inspect(rows, *, release=None, with_groups=False):
    """Use one edge per additional occurrence, even for one large capture group."""
    roles = {}
    seen = {}
    edges = []
    issues = dict.fromkeys(
        (
            "dimension_flags",
            "flat_images",
            "missing_lineage",
            "similarity_unchecked",
            "pixel_copies",
            "similarity_links",
            "unassigned",
        ),
        0,
    )
    for row in rows:
        _require(type(row) is dict and row.keys() == _FIELDS)
        code, role = row["id"], row["role"]
        _require(_number(code) and code not in roles and role in _ROLES)
        roles[code] = role
        issues["unassigned"] += role == "unassigned"
        width, height, span = row["width"], row["height"], row["luma_span"]
        _require(_number(width) and _number(height) and type(span) is int and 0 <= span <= 255)
        issues["dimension_flags"] += not dimensions_ok(row, release)
        issues["flat_images"] += span == 0
        issues["missing_lineage"] += row["parent"] is None or row["session"] is None
        issues["similarity_unchecked"] += row["similarity"] is None
        _require(_digest(row["pixels"]))
        for key in _LINKS:
            value = row[key]
            if key == "similarity" and type(value) is int and value == 0:
                continue
            if value is None:
                continue
            _require(key == "pixels" or _number(value))
            previous = seen.setdefault((key, value), code)
            if code != previous:
                edges.append((previous, code))
                issues["pixel_copies"] += key == "pixels"
                issues["similarity_links"] += key == "similarity"
    groups = leakage.connected_groups(list(roles), edges)
    # Unknown assignments are a separate hold, never a new study partition.
    issues["crossing_groups"] = sum(
        {"train", "validation"} <= {roles[code] for code in group} for group in groups
    )
    counts = dict(Counter(roles.values()))
    if release:
        # A positive group with no peer leaves the similarity review unresolved.
        peers = Counter(r["similarity"] for r in rows if r["similarity"])
        issues["similarity_unchecked"] += sum(n == 1 for n in peers.values())
        plan = sources.plan(release)
        issues["count_mismatch"] = int(len(rows) != plan["record"]["images"])
        issues["split_mismatch"] = int(
            "published_split" in plan and counts != plan["published_split"]
        )
    result = {
        "schema": "fv-training-check-v1",
        "scope": "declared_inventory_only" if release else "generated_only",
        "source": release,
        "rows": len(rows),
        "roles": counts,
        "groups": len(groups),
        "findings": issues,
        "result": "HOLD" if any(issues.values()) else "REVIEW_REQUIRED",
        "independence_established": False,
        "contents_verified": False,
        "training_allowed": False,
        "evaluation_allowed": False,
        "mixing_allowed": False,
    }
    return (result, groups) if with_groups else result


def _no_decimal(value):
    raise ValueError("Non-integer JSON number.")


def read_document(stream, limit=MAX_BYTES):
    raw = stream.read(limit + 1)
    _require(type(raw) is bytes and 0 < len(raw) <= limit)
    try:
        return json.loads(
            raw.decode("utf-8"),
            object_pairs_hook=_unique,
            parse_float=_no_decimal,
            parse_constant=_no_decimal,
        )
    except RecursionError as exc:
        raise ValueError("Invalid inventory depth.") from exc


def inventory_rows(data, source, expected_sha256):
    _require(source in sources.RECEIVABLE and _digest(expected_sha256))
    _require(
        type(data) is dict and data.keys() == {"schema", "source", "release", "sha256", "rows"}
    )
    _require(data["schema"] == SCHEMA and data["source"] == source)
    _require(
        data["release"] == sources.record(source).release and data["sha256"] == expected_sha256
    )
    rows = data["rows"]
    _require(type(rows) is list and 0 < len(rows) <= 20000)
    return rows


def audit(stream, source, expected_sha256):
    """Check a bounded coded inventory against a separately retained receipt."""
    _require(source in sources.RECEIVABLE and _digest(expected_sha256))
    rows = inventory_rows(read_document(stream), source, expected_sha256)
    return _inspect(rows, release=source)


def rehearse(case):
    """Measure generated pixels, keeping reported collection counts entirely separate."""
    _require(case in CASES)
    selected = None if case == "crossing" else dataset_examples.SAMPLES
    review, images = dataset_leakage.inspect(selected, grouped=case != "crossing")
    codes = list(images)
    visual = leakage.connected_groups(
        codes, ((p["left"], p["right"]) for p in review["links"] if p["visual"])
    )
    matches = {
        code: number for number, group in enumerate(visual, 1) if len(group) > 1 for code in group
    }
    rows = []
    for index, row in enumerate(review["rows"], 1):
        code = row["code"]
        image = images[code]
        damaged = case == "quality" and index == 1
        if damaged:
            image = Image.new("RGB", (48, 48))
        low, high = image.convert("L").getextrema()
        rows.append(
            {
                "id": index,
                "role": (
                    "train" if (index if case == "crossing" else row["part"]) % 2 else "validation"
                ),
                "parent": None if damaged else row["part"],
                "session": row["capture"],
                "pixels": dataset_builder._features(image)[0],
                "similarity": matches.get(code, 0),
                "width": image.width,
                "height": image.height,
                "luma_span": high - low,
            }
        )
    return {**_inspect(rows), "case": case}
