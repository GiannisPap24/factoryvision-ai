"""One disposable, two-step rehearsal. Only counts and relative outcomes reach the UI."""

from dataclasses import asdict
from datetime import timedelta

from factoryvision.app import dataset_practice as practice
from factoryvision.inference import dataset_builder as ds
from factoryvision.inference import dataset_manager as manager
from factoryvision.inference import dataset_versioning as service

CLEAN, PARENT, RIGHTS, EXPIRED, MISSING, RELEASE, TRANSFORM, MAPPING = CASES = (
    "Matching records",
    "Broken ancestry",
    "Changed rights",
    "Expired first version",
    "Missing parent receipt",
    "Changed source release",
    "Changed transform",
    "Changed label mapping",
)
FIRST = "10 1 4 7"
SECOND = FIRST + "\n20 2 4 8"


def _sample(example, today, case):
    chain = []
    for i, rows in enumerate((example.prior, example.draft), 1):
        day = today - timedelta(days=30 if i == 1 and case == EXPIRED else 3 - i)
        entry = dict(
            format=ds.FORMAT,
            study=1,
            revision=i,
            parent=None if i == 1 else ("0" * 64 if case == PARENT else chain[0]["version"]),
            created=day.isoformat(),
            deadline=(day + timedelta(days=30 if i == 1 else 90)).isoformat(),
            rights=2 if i == 2 and case == RIGHTS else 1,
            rights_confirmed=True,
            retention_confirmed=True,
            approved_by=None,
            images=[asdict(r) for r in rows],
        )
        chain.append(dict(entry, version=ds._digest(ds._serialize(entry))))
    return ds._serialize(chain)


def rehearse(case):
    """Make the reference independently of the selected fault. Never offer files or receipts."""
    ds._check(case in CASES)
    rows = practice.exercise(practice.CLEAN)
    today = ds._today()
    reference = _sample(rows, today, CLEAN)
    history = manager.history(reference, 1)
    first = service._assemble(reference, history, 1, 1, FIRST, None, None)
    second = service._assemble(reference, history, 2, 1, SECOND, first.receipt, None)
    candidate = _sample(rows, today, case)
    try:
        checked = manager.history(candidate, 1)
    except ds.Rejected:
        if case == PARENT:
            raise ds.Rejected(
                "The second version points to a different parent. Check the original history."
            ) from None
        raise
    codes = {
        RELEASE: SECOND.replace("20 2", "20 3"),
        TRANSFORM: SECOND.replace("2 4 8", "2 5 8"),
        MAPPING: SECOND.replace("4 8", "4 9"),
    }.get(case, SECOND)
    previous = None if case == MISSING else first.receipt
    recovered = service._assemble(candidate, checked, 2, 1, codes, previous, second.receipt)
    ds._check(recovered.manifest == reference)
    return checked.versions
