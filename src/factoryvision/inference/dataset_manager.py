"""5K proposal views and group moves. No image store or execution entry point."""

from dataclasses import dataclass, replace

from factoryvision import proposal_check
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import inspection_access as access
from factoryvision.inference import uploads


@dataclass(frozen=True)
class Revision:
    number: int
    created: str
    deadline: str
    rights: int
    added: int
    total: int


@dataclass(frozen=True)
class History:
    study: int
    versions: tuple[Revision, ...]
    rows: tuple[ds.Record, ...]

    @property
    def deadline(self):
        return min((v.deadline for v in self.versions), default=None)


def history(raw, study):
    """Use only the canonical, unexpired 5K ledger. Do not copy pixels or aliases to tables."""
    chain, rows = ds._ledger(raw)
    ds._check(
        ds._number(study) and (not chain or chain[0]["study"] == study),
        "Study code differs from the previous manifest.",
    )
    versions = []
    total = 0
    for part in chain:
        added = len(part["images"])
        total += added
        versions.append(
            Revision(
                part["revision"], part["created"], part["deadline"], part["rights"], added, total
            )
        )
    return History(study, tuple(versions), rows)


def review(root, raw, *, study, receipt, parent, authorized, retain):
    """Bind the read-only review to both separately held receipts and the study."""
    access.require(root, "export", "dataset-review")
    ds._check(
        authorized is True and retain is True,
        "Confirm permission to review and retain this history.",
    )
    try:
        result = proposal_check.report(raw, receipt, parent)
    except ds.Rejected:
        raise
    except ValueError:
        raise ds.Rejected("Check the full version receipts.") from None
    ds._check(
        result["status"] == "RECEIPTS_MATCH",
        "The receipts do not match this history. Check with the custodian.",
    )
    checked = history(raw, study)
    access.recheck(root)
    return checked


@dataclass(frozen=True)
class Counts:
    images: int
    items: int
    captures: int
    marked: int
    agreed: int
    exposed: int


def counts(rows):
    return Counts(
        len(rows),
        len({r.item for r in rows}),
        len({r.capture for r in rows}),
        sum(r.region is not None for r in rows),
        sum(r.method == ds.TWO for r in rows),
        sum(r.exposure == ds.USED for r in rows),
    )


@dataclass(frozen=True)
class Group:
    """One-based row numbers in cumulative order, including any locked history."""

    fixed: tuple[int, ...]
    draft: tuple[int, ...]
    destinations: tuple[str, ...]


def group(prior, draft, number):
    """Follow item AND capture links transitively, independently of collection code."""
    rows = prior + draft
    ds._check(type(number) is int and len(prior) < number <= len(rows) <= ds.MAX_LEDGER)
    selected = rows[number - 1]
    items, captures = {selected.item}, {selected.capture}
    related = set()
    while True:
        before = len(related)
        for i, record in enumerate(rows, 1):
            if record.item in items or record.capture in captures:
                related.add(i)
                items.add(record.item)
                captures.add(record.capture)
        if len(related) == before:
            break

    fixed = tuple(i for i in sorted(related) if i <= len(prior))
    editable = tuple(i for i in sorted(related) if i > len(prior))
    allowed = []
    for split in ds.SPLITS:
        if any(rows[i - 1].split != split for i in fixed):
            continue
        if all(rows[i - 1].split == split for i in editable):
            continue
        if all(ds.eligible_split(rows[i - 1], split) for i in editable):
            allowed.append(split)
    return Group(fixed, editable, tuple(allowed))


def move(prior, draft, number, split, *, permitted):
    """Do not change any observation, provenance or previous assignment."""
    ds._check(permitted is True, "Check the rights for the destination split first.")
    linked = group(prior, draft, number)
    ds._check(split in linked.destinations, "This group cannot move to the selected split.")
    updated = tuple(
        replace(row, split=split) if i in linked.draft else row
        for i, row in enumerate(draft, len(prior) + 1)
    )
    # Other groups may still need correction. Final export always audits the full ledger.
    protected = uploads.protected_hashes()
    for row in updated:
        ds._validate(row, protected)
    return updated
