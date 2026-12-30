"""5K. Compare the latest proposal manifest with records kept separately."""

from datetime import date

from factoryvision.inference import dataset_builder as builder

MAX_MANIFEST = builder.MAX_MANIFEST


def report(raw, expected, parent=None):
    if not builder._hex(expected) or (parent is not None and not builder._hex(parent)):
        raise ValueError("Invalid receipt.")
    if type(raw) is not bytes:
        raise ValueError("A proposal manifest is required.")
    chain, records = builder._ledger(raw)
    head = chain[-1]
    matches = head["version"] == expected and head["parent"] == parent
    result = {
        "schema": "proposal-custody-v1",
        "status": "RECEIPT_MISMATCH",
        "approval_authenticated": False,
        "rights_verified": False,
        "training_allowed": False,
        "evaluation_allowed": False,
    }
    if not matches:
        return result
    deadline = min(part["deadline"] for part in chain)
    remaining = (date.fromisoformat(deadline) - builder._today()).days
    if remaining <= 0:
        raise ValueError("Retention limit reached.")
    return {
        **result,
        "status": "RECEIPTS_MATCH",
        "revision": len(chain),
        "records": len(records),
        "added_records": len(head["images"]),
        "days_until_first_expiry": remaining,
        "revisions_due_first": sum(part["deadline"] == deadline for part in chain),
        "rights_record_changed": len({part["rights"] for part in chain}) > 1,
        "unattributed_revisions": sum(part["approved_by"] is None for part in chain),
    }
