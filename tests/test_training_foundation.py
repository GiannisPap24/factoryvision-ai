"""5K.2. Only manufactured inventories and generated examples. Never fetch releases."""

import json
from io import BytesIO
from types import SimpleNamespace

import pytest

from factoryvision import readiness
from factoryvision.domain import dataset_sources
from factoryvision.domain import training_sources as sources
from factoryvision.inference import training_intake as checks

SHA = "a" * 64


def _row(i, **values):
    return dict(
        {
            "id": i,
            "role": "train",
            "width": 256,
            "height": 256,
            "luma_span": 140,
            "parent": i,
            "session": i,
            "pixels": f"{i:064x}",
            "similarity": 0,
        },
        **values,
    )


def _data(rows, source=sources.CR7, **updates):
    return json.dumps(
        {
            "schema": checks.SCHEMA,
            "source": source,
            "release": sources.record(source).release,
            "sha256": SHA,
            "rows": rows,
            **updates,
        }
    ).encode()


def test_training_does_not_extend_study_or_grant_access(capsys):
    assert readiness.main(["training"]) == 0
    plans = json.loads(capsys.readouterr().out)
    assert len(plans) == 8 and len(dataset_sources.SOURCE_IDS) == 5
    for key, plan in zip(sources.SOURCE_IDS, plans, strict=True):
        assert plan == sources.plan(key)
        assert plan["record"]["reference"].startswith("https://")
        assert (plan["record"]["route"] != "review_only") == (key in sources.RECEIVABLE)
        assert not any(v for k, v in plan.items() if k.endswith(("_allowed", "_granted")))
    plans[0]["record"].clear()
    assert readiness.main(["training", "--source", sources.CR7]) == 0
    current = json.loads(capsys.readouterr().out)
    assert current["record"]["images"] == 4140 and current["transfer"]["bytes"] == 53049441
    with pytest.raises(ValueError):
        sources.plan("unregistered")


@pytest.mark.parametrize("case", checks.CASES)
def test_pixel_rehearsals(case, capsys):
    assert readiness.main(["training", "--example", case]) == 0
    report = json.loads(capsys.readouterr().out)
    flags = report["findings"]
    assert report["source"] is None and not report["training_allowed"]
    if case == "crossing":
        assert flags["pixel_copies"] == 1 and flags["crossing_groups"] == 4
        assert flags["similarity_links"] == 3
    elif case == "quality":
        assert flags["flat_images"] == flags["dimension_flags"] == flags["missing_lineage"] == 1
    else:
        assert not any(flags.values()) and report["groups"] == 8
    assert (report["result"] == "HOLD") == (case != "grouped")


def test_transitive_split_leakage_and_unknowns():
    rows = [
        _row(1),
        _row(2, parent=1),
        _row(3, session=2, similarity=7),
        _row(4, similarity=7),
        _row(5, pixels=f"{4:064x}", role="validation"),
        _row(6, role="unassigned", similarity=None, session=None, width=257),
    ]
    report = checks.audit(BytesIO(_data(rows, sources.SYNTH)), sources.SYNTH, SHA)
    assert report["result"] == "HOLD" and report["groups"] == 2
    assert all(count == 1 for name, count in report["findings"].items() if name != "flat_images")
    assert SHA not in json.dumps(report)


def test_full_size_coded_inventory_is_never_permission(monkeypatch, capsys):
    rows = [_row(i, role="train" if i <= 12000 else "validation") for i in range(1, 15001)]
    args = ["training", "--source", sources.SYNTH, "--inventory-stdin", "--expected-sha256", SHA]
    for data, code in [(_data(rows, sources.SYNTH), 0), (_data(rows[:-1], sources.SYNTH), 2)]:
        monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(data)))
        assert readiness.main(args) == code
        result = json.loads(capsys.readouterr().out)
        assert result["groups"] == result["rows"]
        assert result["result"] == ("HOLD" if code else "REVIEW_REQUIRED")
        assert not result["training_allowed"] and not result["independence_established"]
        assert not result["contents_verified"] and not result["evaluation_allowed"]


@pytest.mark.parametrize(
    "extra",
    [
        ["--source", "unrecognized"],
        ["--source", "chukyo", "--source", "nattee"],
        ["--example", "grouped", "--source", sources.CR7],
        ["--example", "unsafe"],
        ["--expected-sha256", SHA],
        ["--inventory-stdin", "--source", sources.SYNTH],
        ["--inventory-stdin", "--source", "nattee", "--expected-sha256", SHA],
        ["--inventory-stdin", "--source", sources.CR7, "--expected-sha256", "sensitive"],
    ],
)
def test_bad_requests_never_read_or_echo(extra, monkeypatch, capsys):
    monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=None))
    assert readiness.main(["training", *extra]) == 2
    out = capsys.readouterr()
    assert not out.err and json.loads(out.out) == {
        "error": "CHECK_UNAVAILABLE",
        "deployment_allowed": False,
    }


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"\xff",
        b'{"id":2,"id":2}',
        b"[" * 5000,
        b"0" * (checks.MAX_BYTES + 1),
        _data([]),
        _data([_row(1), _row(1)]),
        _data([_row(1)], filename="secret"),
        _data([_row(1)], sha256="b" * 64),
        _data([_row(1)], release="v0"),
        _data([_row(1)], sources.SYNTH),
        _data([_row(1, role="test")]),
        _data([_row(1, width=True)]),
        _data([_row(1, session="lost")]),
        _data([_row(1, pixels=None)]),
        _data([_row(1, similarity=False)]),
        _data([_row(1, luma_span=256)]),
        _data([_row(1, id=True)]),
    ],
    ids=lambda raw: str(len(raw)),
)
def test_malformed_inventories_rejected(raw):
    with pytest.raises(ValueError):
        checks.audit(BytesIO(raw), sources.CR7, SHA)
