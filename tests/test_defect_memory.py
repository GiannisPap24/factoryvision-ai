"""Only fabricated records, never private archives or model calls."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
from test_history_export import seed
from test_review import TIME, records

from factoryvision.demo import build_demo
from factoryvision.inference import defect_memory as mem
from factoryvision.inference import review as rv


def reviewed(day, *, decision=rv.Decision.AGREES_WITH_RESULT, model="autoencoder"):
    return rv.revise(
        records(model=model)[0],
        decision,
        "Never display this note",
        TIME.replace("01T", f"{day:02d}T"),
    )


def test_history_ranks_individual_methods_across_workflows(tmp_path):
    a, b, c, d = seed(tmp_path)
    rows = mem.saved((a, b, c, d))
    query = rows[-1]
    result = mem.nearest(query, rows)
    assert [h.reading.workflow for h in result.matches] == ["Compare", "Batch"]
    assert all(h.gap == 0 and h.reading.decision is None for h in result.matches)
    assert result.excluded == {"Different setup": 2, "Same ID": 1}
    assert not mem.nearest(rows[0], rows).matches
    assert mem.nearest(rows[0], rows).excluded == {"Same time or later": 4, "Same ID": 1}


@pytest.mark.parametrize(
    "change",
    [{"artifact": "1" * 64}, {"model": "other"}, {"threshold": None}, {"category": "metalparts"}],
)
def test_exact_method_required(change):
    q = mem.observation(reviewed(3))
    old = mem.observation(reviewed(1))
    assert not mem.nearest(q, (replace(old, **change),)).matches


def test_nearest_per_inspection_then_time_and_id_even_with_equal_decimal_distances():
    q = replace(mem.observation(reviewed(3)), score=0.2)
    a = replace(mem.observation(reviewed(1)), score=0.3)
    b = replace(a, score=0.1, image="Image 003", decision=rv.Decision.NEEDS_FURTHER_REVIEW)
    c = replace(b, identity="fvi1-" + "1" * 32, time=reviewed(2).reviewed_at_utc)
    d = replace(c, identity="fvi1-" + "0" * 32)
    rows = (b, c, d, a, replace(a, image="Image 002", score=1.5))
    result = mem.nearest(q, rows)
    assert [m.reading for m in result.matches] == [d, c, a]
    assert result.matches[-1] == mem.Match(a, Fraction(1, 10), 2)
    assert result == mem.nearest(q, reversed(rows))
    assert result.excluded == {"Other inputs under the same ID": 2}
    filtered = mem.nearest(q, rows, follow_up=True)
    assert [m.reading for m in filtered.matches] == [d, c, b]
    assert filtered.excluded == {"Other decision": 2}


def test_current_and_pending_resets_cannot_be_prior_evidence(tmp_path):
    old = reviewed(1)
    pending = rv.revise(old, rv.Decision.NOT_REVIEWED, "", reviewed(2).reviewed_at_utc)
    query = mem.observation(reviewed(3))
    live = mem.observation(records()[0], opened=TIME)
    assert not mem.nearest(live, (mem.observation(old),)).matches
    rows = mem.read_reviews([rv.json_bytes((pending,)), rv.json_bytes(records())])
    assert mem.nearest(query, rows).excluded == {"Pending": 2}
    with pytest.raises(mem.MemoryInvalid):
        mem.nearest(rows[1], rows)
    with pytest.raises(mem.MemoryInvalid):
        mem.nearest(query, mem.saved(seed(tmp_path)))
    with pytest.raises(mem.MemoryInvalid):
        mem.read_reviews([rv.json_bytes((old,)), rv.json_bytes((pending,))])


def test_project_only_current_observations_and_allow_multi_input_exports():
    a = reviewed(1)
    b = replace(a, evidence=replace(a.evidence, image_id="Image 003"))
    changed = rv.revise(
        b, rv.Decision.DISAGREES_WITH_RESULT, "Different", reviewed(2).reviewed_at_utc
    )
    metal = records("metalparts", "metalparts_autoencoder")
    rows = mem.read_reviews([rv.json_bytes((a, changed)), rv.json_bytes(metal)])
    assert "Never display" not in repr(rows) and "Different" not in repr(rows)
    assert rows[1].decision == rv.Decision.DISAGREES_WITH_RESULT and rows[1].revision == 2
    assert rows[2].threshold is rows[2].flag is None
    other = reviewed(1, model="spatial_mean")
    same = replace(other.evidence, inspection_id=a.evidence.inspection_id)
    assert len(mem.read_reviews([rv.json_bytes((a, replace(other, evidence=same)))])) == 2
    mixed = replace(other, evidence=replace(same, image_id="Image 002"))
    for invalid in [(a, mixed), (b, a), rv.demo_records(build_demo().report)]:
        with pytest.raises(mem.MemoryInvalid):
            mem.read_reviews([rv.json_bytes(invalid)])


@pytest.mark.parametrize(
    "field,value",
    [
        ("decision", "NOT_REVIEWED"),
        ("revision", True),
        ("comment", "other"),
        ("schema_version", 99),
        ("reviewed_at_utc", None),
        ("reviewer_provenance", "external"),
        ("history", []),
        ("history", [{}] * 21),
        ("unknown", True),
        ("evidence", None),
        ("evidence.artifact_sha256", "0" * 64),
        ("evidence.score", float("inf")),
        ("evidence.origin", "synthetic_demo"),
        ("evidence.threshold", 99.0),
        ("evidence.research_flag", None),
        ("evidence.image_id", "Image 023"),
    ],
)
def test_reject_inconsistent_or_unregistered_files_as_a_group(field, value):
    raw = rv.document((reviewed(2),))
    row = raw["records"][0]
    if "." in field:
        row = row["evidence"]
    row[field.split(".")[-1]] = value
    with pytest.raises(mem.MemoryInvalid):
        mem.read_reviews([rv.json_bytes((reviewed(1),)), json.dumps(raw).encode()])


def test_file_bounds_and_duplicate_or_ill_formed_json():
    data = rv.json_bytes((reviewed(1),))
    for payload in [
        b"",
        b"[]",
        b"\xff",
        b'{"records":[]}',
        b"[" * 5000,
        data.replace(b'"revision": 1', b'"revision": 1, "revision": 1'),
    ]:
        with pytest.raises(mem.MemoryInvalid):
            mem.read_reviews([payload])
    mem.check_sizes([mem.MAX_BYTES] * 4)
    for sizes in [[], [mem.MAX_BYTES + 1], [1] * 11, [mem.MAX_BYTES] * 4 + [1]]:
        with pytest.raises(mem.MemoryInvalid):
            mem.check_sizes(sizes)
