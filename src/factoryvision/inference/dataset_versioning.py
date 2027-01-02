"""Detached 5K provenance receipts and deterministic reconstruction of a ledger prefix."""

import json
import re
from dataclasses import asdict, dataclass, field

from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_manager as manager
from factoryvision.inference import inspection_access as access

MAX_CODES = ds.MAX_LEDGER * 48
CODES_ERROR = "Supply one line of four positive codes for each source in this version."
RIGHTS_ERROR = "Rights differ. Stop and check the full history with the custodian."
PARENT_ERROR = "Check the separate parent provenance receipt and the earlier source records."
MATCH_ERROR = "Reproduction blocked. Check the version and the three records for each source."
_LINE = re.compile(r"[1-9][0-9]{0,8}(?: [1-9][0-9]{0,8}){3}")


@dataclass(frozen=True)
class Result:
    revision: int
    count: int
    deadline: str
    receipt: str
    provenance: bytes = field(repr=False)
    manifest: bytes | None = field(repr=False)


def _records(text, sources):
    ds._check(type(text) is str and 0 < len(text) <= MAX_CODES, CODES_ERROR)
    entries = {}
    for line in text.replace("\r\n", "\n").removesuffix("\n").split("\n"):
        ds._check(_LINE.fullmatch(line), CODES_ERROR)
        source, release, transform, mapping = map(int, line.split(" "))
        ds._check(source not in entries, CODES_ERROR)
        entries[source] = dict(source=source, release=release, transform=transform, mapping=mapping)
    ds._check(entries.keys() == sources, CODES_ERROR)
    return entries


def _receipt(chain, steps, sources, records):
    return ds._serialize(
        dict(
            schema="fv-proposal-provenance-v1",
            study=chain[0]["study"],
            manifest_format=ds.FORMAT,
            manifest_sha256=ds._digest(ds._serialize(chain)),
            normalization="upright-opaque-rgb-png-v1",
            annotations="reviewed-observation-pixel-bounds-v1",
            sources=[records[n] for n in sorted(sources)],
            revisions=steps,
            approval_authenticated=False,
            rights_verified=False,
            training_allowed=False,
            evaluation_allowed=False,
        )
    )


def _assemble(raw, history, target, rights, codes, previous, expected):
    # Use the approved row order, original dates and original attribution, even on another station.
    ds._check(ds._number(target) and target <= len(history.versions))
    ds._check(
        ds._number(rights) and all(v.rights == rights for v in history.versions), RIGHTS_ERROR
    )
    ds._check(previous is None if target == 1 else ds._hex(previous), PARENT_ERROR)
    reference = json.loads(raw)
    count = history.versions[target - 1].total
    records = _records(codes, {r.source for r in history.rows[:count]})
    chain, steps, seen = [], [], set()
    parent = None
    for v in history.versions[:target]:
        rows = history.rows[v.total - v.added : v.total]
        sources = sorted({row.source for row in rows})
        seen.update(sources)
        entry = dict(
            format=ds.FORMAT,
            study=history.study,
            revision=v.number,
            parent=parent,
            created=v.created,
            deadline=v.deadline,
            rights=rights,
            rights_confirmed=True,
            retention_confirmed=True,
            approved_by=reference[v.number - 1]["approved_by"],
            images=[asdict(row) for row in rows],
        )
        version = ds._digest(ds._serialize(entry))
        ds._check(version == reference[v.number - 1]["version"], MATCH_ERROR)
        chain.append(dict(entry, version=version))
        steps.append(
            dict(
                revision=v.number,
                version=version,
                parent=parent,
                rights=rights,
                created=v.created,
                deadline=v.deadline,
                sources=sources,
                added=v.added,
                total=v.total,
            )
        )
        parent = version
        if v.number == target - 1:
            ds._check(ds._digest(_receipt(chain, steps, seen, records)) == previous, PARENT_ERROR)
    manifest = ds._serialize(chain)
    ds._check(manifest == ds._serialize(reference[:target]), MATCH_ERROR)
    data = _receipt(chain, steps, seen, records)
    digest = ds._digest(data)
    if expected is not None:
        ds._check(digest == expected, MATCH_ERROR)
    # Even a shorter recovery must respect the earliest deadline of the entire supplied file.
    ds._check(ds._today().isoformat() < history.deadline, "The retention period has ended.")
    return Result(target, count, history.deadline, digest, data, manifest if expected else None)


def _check_version(root, raw, *, rights, codes, previous, confirmed, target, expected, **review):
    history = manager.review(root, raw, **review)
    ds._check(confirmed is True, "Confirm the current rights and source records.")
    result = _assemble(
        raw,
        history,
        len(history.versions) if target is None else target,
        rights,
        codes,
        previous,
        expected,
    )
    access.recheck(root)
    return result


def record(root, raw, *, approved, **inputs):
    """First recording for the current head only. Never return a recovered manifest here."""
    ds._check(approved is True, "Confirm the custodian approved this new record.")
    return _check_version(root, raw, target=None, expected=None, **inputs)


def reproduce(root, raw, *, target, expected, **inputs):
    """Require the independently kept digest for the exact version being recovered."""
    ds._check(ds._number(target) and ds._hex(expected), MATCH_ERROR)
    return _check_version(root, raw, target=target, expected=expected, **inputs)


def delivery(root, result, *, manifest=False):
    """Do not capture the supplied cumulative history in the deferred callback."""
    data = result.manifest if manifest else result.provenance
    deadline = result.deadline
    ds._check(type(data) is bytes)
    deliver = access.download(data)

    def serve():
        if ds._today().isoformat() >= deadline:
            return b""
        if callable(deliver):
            return deliver()
        return b"" if access.protected(root) else data

    return serve
