"""Two fictional inventories. Local ID reuse alone must never link releases."""

import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace

import pytest
from test_training_foundation import SHA, _data, _row
from test_training_foundation_custody import START, _packet

from factoryvision import readiness
from factoryvision.domain.training_sources import CR7, SYNTH, fingerprint
from factoryvision.inference import dataset_builder
from factoryvision.inference import training_overlap as overlap

OTHER = "b" * 64
LINK = {CR7: 1, SYNTH: 2, "kind": "capture"}


def _input(when=START):
    packets = {"schema": overlap.SCHEMA, "links": []}
    anchors = {}
    for key, sha, offset in ((CR7, SHA, 0), (SYNTH, OTHER, 100)):
        part = _packet(key, when)
        part["receipt"]["sha256"] = sha
        rows = [_row(i, pixels=f"{i + offset:064x}") for i in range(1, 4)]
        rows[-1]["role"] = "validation"
        part["inventory"] = json.loads(_data(rows, key, sha256=sha))
        anchors[key] = (sha, fingerprint(part["receipt"]))
        packets[key] = part
    return packets, anchors


def _check(packet, anchors, clock=START):
    return overlap.audit(BytesIO(json.dumps(packet).encode()), anchors, now=clock)


def test_separate_generated_groups_and_manual_bridge(capsys):
    for case in overlap.CASES:
        assert readiness.main(["training", "--example", case]) == 0
        data = json.loads(capsys.readouterr().out)
        assert data == overlap.rehearse(case)
        assert data["scope"] == "generated_only" and not data["archives_read"]
        assert not data["independence_established"] and not data["mixing_allowed"]
        if case == "separate":
            assert data["status"] == "REVIEW_REQUIRED" and data["linked_groups"] == 0
        else:
            assert data["status"] == "HOLD" and data["linked_groups"] == 1
            assert data["linked_rows"] == {CR7: 2, SYNTH: 2}
            assert data["distinct_shared_pixels"] == data["crossing_groups"] == 1
    with pytest.raises(ValueError):
        overlap.rehearse("unknown")


def test_only_coded_relationships_cross_boundaries():
    p, anchors = _input()
    report = _check(p, anchors)
    assert report["reasons"] == ["local_hold"] and report["linked_groups"] == 0
    p["links"] = None
    assert "links_unreviewed" in _check(p, anchors)["reasons"]
    p["links"] = [LINK]
    p[CR7]["inventory"]["rows"][1]["parent"] = 1
    p[SYNTH]["inventory"]["rows"][2]["session"] = 2
    result = _check(p, anchors)
    assert result["linked_rows"] == {CR7: 2, SYNTH: 2} and result["distinct_shared_pixels"] == 0
    assert result["crossing_groups"] == 1 and result["declared_links"] == {"capture": 1}
    p[CR7]["inventory"]["rows"].reverse()
    assert _check(p, anchors) == result
    for private in (SHA, OTHER, f"{1:064x}", anchors[CR7][1], "received_at"):
        assert private not in json.dumps(result)


def test_cross_inventory_pixels_count_once_and_protect_practice():
    p, anchors = _input()
    protected = next(iter(dataset_builder._practice_pixels()))
    for key in (CR7, SYNTH):
        for row in p[key]["inventory"]["rows"]:
            row["pixels"] = protected
    result = _check(p, anchors)
    assert set(result["reasons"]) == {"local_hold", "practice", "overlap"}
    assert result["distinct_shared_pixels"] == 1 and result["linked_groups"] == 1
    assert result["linked_rows"] == {CR7: 3, SYNTH: 3}
    assert result["crossing_groups"] == 1
    assert protected not in json.dumps(result)


@pytest.mark.parametrize(
    "links",
    [
        {},
        [None],
        [LINK, LINK],
        [dict(LINK, kind="other")],
        [dict(LINK, name="private")],
        [{**LINK, CR7: True}],
        [{**LINK, SYNTH: 0}],
        [{**LINK, SYNTH: 4}],
        [LINK] * 20001,
    ],
)
def test_bad_manual_links_rejected(links):
    p, anchors = _input()
    with pytest.raises(ValueError):
        _check(dict(p, links=links), anchors)


def test_two_live_receipts_before_processing(monkeypatch):
    p, anchors = _input()

    def unexpected(*a):
        pytest.fail("Do not process inventories before both receipts match.")

    monkeypatch.setattr(overlap.training_intake, "inventory_rows", unexpected)
    for clock in (START + timedelta(days=30), START - timedelta(seconds=1)):
        with pytest.raises(ValueError):
            _check(p, anchors, clock)
    for updates in ((OTHER, "c" * 64), (SHA, anchors[SYNTH][1]), (OTHER,), ("private", OTHER)):
        with pytest.raises(ValueError):
            _check(p, {**anchors, SYNTH: updates})
    p[SYNTH]["receipt"]["retain_days"] = 29
    with pytest.raises(ValueError):
        _check(p, anchors)
    with pytest.raises(ValueError):
        _check(dict(p, extra=1), anchors)


def test_overlap_cli_checks_both_anchors(monkeypatch, capsys):
    p, anchors = _input(datetime.now(UTC) - timedelta(minutes=1))
    args = ["overlap", "--stdin"]
    for key in (CR7, SYNTH):
        args.extend([f"--{key}-archive", anchors[key][0], f"--{key}-receipt", anchors[key][1]])
    monkeypatch.setattr(
        readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(json.dumps(p).encode()))
    )
    assert readiness.main(args) == 2
    assert json.loads(capsys.readouterr().out)["reasons"] == ["local_hold"]
    assert readiness.main([*args, "--cr7-det-receipt", "private"]) == 2
    assert "private" not in capsys.readouterr().out
