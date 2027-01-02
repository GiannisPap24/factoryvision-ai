"""Fictional declarations only. Exercise the two shapes and both receipt routes."""

import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace

import pytest
from test_training_foundation import SHA, _data, _row

from factoryvision import readiness
from factoryvision.domain import training_sources as sources
from factoryvision.domain.training_sources import CR7, SYNTH
from factoryvision.inference import dataset_builder, training_intake
from factoryvision.inference import training_custody as custody

START = datetime(2027, 1, 1, 12, 30, 1, 11, UTC)
BOX = "5 0.5 0.5 0.5 0.25"


def _packet(key=CR7, when=START):
    return {
        "receipt": {
            "schema": "fv-training-receipt-v2",
            "retain_days": 30,
            "status": "QUARANTINED",
            "received_at": when.isoformat(),
            "bytes": sources.CR7_BYTES if key == CR7 else 42,
            "sha256": SHA,
            "expected_sha256_matched": key == SYNTH,
            "publisher_md5_matched": key == CR7,
            "verified_contents": False,
            "plan": sources.plan(key),
        }
    }


def _audit(p, key=CR7, days=30, clock=START, anchor=None):
    return custody.audit(
        BytesIO(json.dumps(p).encode()),
        key,
        SHA,
        anchor or sources.fingerprint(p["receipt"]),
        days,
        now=clock,
    )


@pytest.mark.parametrize("key", [CR7, SYNTH])
def test_deadline_is_exclusive_and_never_extends_custody(key):
    p = _packet(key)
    end = START + timedelta(days=30)
    before = _audit(p, key, clock=end - timedelta(microseconds=1))
    assert before["status"] == "REVIEW_REQUIRED" and before["deadline"] == end.isoformat()
    assert before["receipt_matched"] and "reconciliation" not in before
    assert not any(v for k, v in before.items() if k.endswith(("_allowed", "_granted")))
    assert not before["archive_read"] and not before["verified_contents"]
    assert SHA not in json.dumps(before)
    p.update(inventory=None, annotations=None)
    assert _audit(p, key, clock=end)["status"] == "EXPIRED"
    shorter = _packet(key)
    shorter["receipt"]["retain_days"] = 1
    assert _audit(shorter, key, days=1, clock=START + timedelta(days=1))["status"] == "EXPIRED"
    with pytest.raises(ValueError):
        _audit(shorter, key, days=30, clock=START + timedelta(days=2))
    early = _audit(p, key, clock=START - timedelta(microseconds=1))
    assert early["status"] == "CLOCK_CONFLICT" and "reconciliation" not in early
    for value in (True, 0, 31):
        with pytest.raises(ValueError):
            _audit(p, key, days=value)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bytes", True),
        ("bytes", 1),
        ("status", "OK"),
        ("sha256", "b" * 64),
        ("received_at", "2027-01-02"),
        ("received_at", "2027-01-02T00:00:00+02:00"),
        ("received_at", "9999-12-31T23:59:59+00:00"),
        ("publisher_md5_matched", 1),
        ("verified_contents", 0),
        ("expected_sha256_matched", 1),
        ("name", "private"),
        ("plan", sources.plan(SYNTH)),
        ("schema", "new"),
    ],
)
def test_refuse_drift_even_with_a_recomputed_digest(field, value):
    p = _packet()
    p["receipt"][field] = value
    with pytest.raises(ValueError):
        _audit(p)


def test_separate_digest_nested_permissions_size_and_unknown_fields():
    p = _packet(SYNTH)
    with pytest.raises(ValueError):
        _audit(p, SYNTH, anchor="0" * 64)
    with pytest.raises(ValueError):
        _audit(p, CR7)
    for field, value in (("bytes", sources.MAX_ARCHIVE + 1), ("expected_sha256_matched", False)):
        q = _packet(SYNTH)
        q["receipt"][field] = value
        with pytest.raises(ValueError):
            _audit(q, SYNTH)
    p["receipt"]["plan"]["training_allowed"] = 0
    with pytest.raises(ValueError):
        _audit(p, SYNTH)
    for extra in ({"inventory": {}}, {"annotations": []}, {"path": "private"}):
        with pytest.raises(ValueError):
            _audit(dict(_packet(), **extra))


def _with_pairs(key, rows, labels):
    return dict(
        _packet(key),
        inventory=json.loads(_data(rows, key)),
        annotations=[{"id": i, "label": text} for i, text in enumerate(labels, 1)],
    )


def test_label_audit_propagates_groups_and_never_exports_rows():
    p = _with_pairs(
        CR7,
        [
            _row(1),
            _row(2, parent=1),
            _row(3, session=2),
            _row(4, width=6),
            _row(5, pixels=next(iter(dataset_builder._practice_pixels()))),
            _row(6),
            _row(7, role="validation"),
            _row(8),
        ],
        ["private", BOX, BOX, BOX, BOX, BOX, BOX],
    )
    p["annotations"].append({"id": 9, "label": BOX})
    report = _audit(p)
    assert report["status"] == "HOLD"
    result = report["reconciliation"]
    assert result["counts"] == dict(train=1, validation=1, excluded=6)
    assert result["row_issues"] == dict(
        bad_format=1, linked_hold=2, dimensions=1, practice=1, missing_label=1
    )
    assert result["unmatched_annotations"] == 1 and "box_total" in result["flags"]
    output = json.dumps(report)
    assert all(value not in output for value in ("private", SHA, BOX, f"{3:064x}"))
    p["inventory"]["rows"].reverse()
    p["annotations"].reverse()
    assert _audit(p) == report
    p["receipt"]["received_at"] = (START - timedelta(hours=1)).isoformat()
    assert _audit(p)["reconciliation"]["review_sha256"] != result["review_sha256"]


def test_synthetic_wrong_size_and_unbalanced_classes_are_held():
    p = _with_pairs(SYNTH, [_row(1, height=257), _row(2), _row(3)], ["Normal", "Normal", "Scratch"])
    rec = _audit(p, SYNTH)["reconciliation"]
    assert rec["flags"] == ["missing_role", "class_split", "inventory_or_pairs"]
    assert rec["annotation_counts"]["train"]["Normal"] == 1
    assert rec["row_issues"] == {"dimensions": 1}
    p["inventory"]["sha256"] = "b" * 64
    with pytest.raises(ValueError):
        _audit(p, SYNTH)


@pytest.mark.parametrize(
    "labels",
    [
        None,
        [{}],
        [{"id": True, "label": "X"}],
        [{"id": 1, "label": True}],
        [{"id": 1, "label": "A" * 32769}],
        [{"id": 1, "label": "\n" * 30001}],
        [{"id": 1, "label": BOX}] * 2,
        [{"id": 2, "label": BOX, "filename": "private"}],
    ],
)
def test_invalid_or_excess_pairs(labels):
    p = _with_pairs(CR7, [_row(1)], [])
    p["annotations"] = labels
    with pytest.raises(ValueError):
        _audit(p)


@pytest.mark.parametrize("key", [SYNTH, CR7])
def test_full_size_fabricated_declarations_never_promote(key):
    count = sources.record(key).images
    split = 12000 if key == SYNTH else 3300
    rows = [_row(i, role="train" if i <= split else "validation") for i in range(1, count + 1)]
    if key == SYNTH:
        labels = ["Scratch", "Crack", "Rust", "Hole", "Normal"] * (count // 5)
    else:
        extra = "\n5 .25 .25 .2 .2"
        third = "\n5 .75 .75 .2 .2"
        labels = [
            "\n".join(
                str(i % 7) + line[1:]
                for line in (BOX + extra + (third if i < 11020 - 2 * count else "")).splitlines()
            )
            for i in range(count)
        ]
    p = _with_pairs(key, rows, labels)
    result = _audit(p, key)
    assert result["status"] == "REVIEW_REQUIRED" and not result["training_allowed"]
    summary = result["reconciliation"]
    assert not summary["flags"] and not summary["row_issues"]
    assert summary["counts"] == dict(train=split, validation=count - split, excluded=0)
    p["inventory"]["rows"][0]["similarity"] = 7
    alone = training_intake.audit(BytesIO(json.dumps(p["inventory"]).encode()), key, SHA)
    assert alone["result"] == "HOLD" and alone["findings"]["similarity_unchecked"] == 1
    assert _audit(p, key)["status"] == "HOLD"
    p["inventory"]["rows"][0]["similarity"] = 0
    if key == SYNTH:
        p["annotations"][0]["label"] = "Normal"
        assert _audit(p, key)["reconciliation"]["flags"] == ["class_split"]


def test_custody_cli_no_echo(monkeypatch, capsys):
    with pytest.raises(ValueError):
        custody.audit(None, CR7, "bad", SHA, 1)
    with pytest.raises(ValueError):
        custody.audit(None, CR7, SHA, "bad", 1)
    p = _packet(CR7, datetime.now(UTC) - timedelta(hours=1))
    p["receipt"]["retain_days"] = 2
    sha = sources.fingerprint(p["receipt"])
    args = [
        "custody",
        "--source",
        CR7,
        "--archive-sha256",
        SHA,
        "--receipt-sha256",
        sha,
        "--retain-days",
        "2",
        "--stdin",
    ]

    def invoke(payload, extra=()):
        monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(payload)))
        rc = readiness.main([*args, *extra])
        return rc, json.loads(capsys.readouterr().out)

    rc, result = invoke(json.dumps(p).encode())
    assert rc == 0 and result["status"] == "REVIEW_REQUIRED"
    p.update(inventory=json.loads(_data([_row(1)])), annotations=[])
    rc, result = invoke(json.dumps(p).encode())
    assert rc == 2 and result["status"] == "HOLD"
    for payload in (
        b'{"private":1,"private":2}',
        b'{"value":NaN}',
        b'{"num":1.0}',
        b"X" * (training_intake.MAX_BYTES + 1),
        b"[" * 5000,
        b"\xff",
    ):
        rc, result = invoke(payload)
        assert rc == 2 and result == {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False}
    assert invoke(b"{}", ["--retain-days", "3"])[0] == 2
