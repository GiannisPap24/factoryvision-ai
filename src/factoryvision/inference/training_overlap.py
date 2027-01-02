"""5K.2.3. Reconcile separate coded inventories without pooling or publishing row IDs."""

from collections import Counter
from datetime import UTC, datetime

from factoryvision.domain import leakage
from factoryvision.domain import training_sources as sources
from factoryvision.domain.training_sources import CR7, SYNTH
from factoryvision.inference import (
    dataset_builder,
    training_custody,
    training_dataset,
    training_intake,
)

SCHEMA = "fv-training-overlap-v1"
KINDS = ("parent", "capture", "derivative", "visual")
CASES = ("separate", "bridge")


def _require(ok):
    if not ok:
        raise ValueError("Invalid overlap declaration.")


def _links(records, roles):
    _require(records is None or (type(records) is list and len(records) <= 20000))
    seen = set()
    for item in records or []:
        _require(type(item) is dict and item.keys() == {CR7, SYNTH, "kind"})
        x, y, kind = item[CR7], item[SYNTH], item["kind"]
        _require(training_intake._number(x) and training_intake._number(y) and kind in KINDS)
        _require((CR7, x) in roles and (SYNTH, y) in roles and (x, y, kind) not in seen)
        seen.add((x, y, kind))
    return sorted(seen)


def _compare(batches, links, anchors=None):
    roles, screen, edges, shared = {}, {}, [], {}
    for key in (CR7, SYNTH):
        rows = batches[key]
        report, groups = training_intake._inspect(
            rows, release=key if anchors else None, with_groups=True
        )
        screen[key] = report
        for group in groups:
            edges.extend(((key, group[0]), (key, peer)) for peer in group[1:])
        pixels = {}
        for row in rows:
            node = (key, row["id"])
            roles[node] = row["role"]
            # Within-source duplicates already belong to a connected group.
            pixels.setdefault(row["pixels"], node)
        shared[key] = pixels
    common = shared[CR7].keys() & shared[SYNTH].keys()
    edges.extend((shared[CR7][digest], shared[SYNTH][digest]) for digest in common)
    checked = _links(links, roles)
    edges.extend(((CR7, x), (SYNTH, y)) for x, y, _ in checked)
    components = leakage.connected_groups(list(roles), edges)
    across = [group for group in components if len({s for s, _ in group}) > 1]
    related = Counter(key for group in across for key, _ in group)
    conflicts = sum({"train", "validation"} <= {roles[n] for n in group} for group in across)
    reasons = []
    if any(v["result"] == "HOLD" for v in screen.values()):
        reasons.append("local_hold")
    if anchors and any(
        d in dataset_builder._practice_pixels() or d in dataset_builder._resolution_pixels()
        for pixels in shared.values()
        for d in pixels
    ):
        reasons.append("practice")
    if links is None:
        reasons.append("links_unreviewed")
    if across:
        reasons.append("overlap")
    review = {
        "anchors": anchors,
        "links": checked if links is not None else None,
        "batches": {k: sorted(rows, key=lambda r: r["id"]) for k, rows in batches.items()},
    }
    return {
        "schema": SCHEMA,
        "scope": "declarations_only" if anchors else "generated_only",
        "source": None,
        "checks": screen,
        "review_sha256": sources.fingerprint(review),
        "status": "HOLD" if reasons else "REVIEW_REQUIRED",
        "reasons": reasons,
        "distinct_shared_pixels": len(common),
        "linked_groups": len(across),
        "linked_rows": {k: related[k] for k in (CR7, SYNTH)},
        "crossing_groups": conflicts,
        "declared_links": dict(Counter(kind for _, _, kind in checked)),
        "archives_read": False,
        "independence_established": False,
        "data_access_granted": False,
        "training_allowed": False,
        "mixing_allowed": False,
        "evaluation_allowed": False,
        "deployment_allowed": False,
        "5f_b_allowed": False,
    }


def audit(stream, anchors, *, now=None):
    _require(type(anchors) is dict and anchors.keys() == {CR7, SYNTH})
    for pair in anchors.values():
        _require(
            type(pair) is tuple and len(pair) == 2 and all(training_intake._digest(v) for v in pair)
        )
    _require(anchors[CR7][0] != anchors[SYNTH][0])
    data = training_intake.read_document(stream)
    _require(
        type(data) is dict
        and data.keys() == {"schema", CR7, SYNTH, "links"}
        and data["schema"] == SCHEMA
    )
    clock = datetime.now(UTC) if now is None else now
    for key in (CR7, SYNTH):
        part = data[key]
        _require(type(part) is dict and part.keys() == {"receipt", "inventory"})
        receipt = part["receipt"]
        _require(type(receipt) is dict)
        result = training_custody.compare_receipt(
            receipt, key, *anchors[key], receipt.get("retain_days"), clock
        )
        _require(result["status"] == "REVIEW_REQUIRED")
    rows = {
        key: training_intake.inventory_rows(data[key]["inventory"], key, anchors[key][0])
        for key in (CR7, SYNTH)
    }
    return _compare(rows, data["links"], anchors)


def rehearse(case):
    _require(case in CASES)
    batches = {key: training_dataset._examples(key, "baseline")[0] for key in (CR7, SYNTH)}
    links = []
    if case == "bridge":
        # Declare one copied pixel identity and a second connection through a
        # shared session. This exercises the graph, not measured visual similarity.
        batches[SYNTH][8]["pixels"] = batches[CR7][0]["pixels"]
        batches[CR7][1]["session"] = 1
        links = [{CR7: 2, SYNTH: 10, "kind": "derivative"}]
    return {**_compare(batches, links), "case": case}
