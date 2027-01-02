"""Only generated declarations. No files, images, model or historical evaluation."""

import json
from datetime import UTC, datetime, timedelta
from io import BytesIO
from types import SimpleNamespace

import pytest
from test_training_foundation_custody import SHA, START, _packet

from factoryvision import readiness
from factoryvision.domain import scratch_study as study
from factoryvision.domain.training_sources import canonical, fingerprint
from factoryvision.inference import scratch_study as review


def _make(clock=START):
    data = {
        **_packet(when=clock),
        "schema": review.SCHEMA,
        "screen": [],
        "lineage": [],
        "reviews": [],
    }
    for i in range(1, 4141):
        key = fingerprint(i)
        held = i > 24
        prior = "held" if held else ("A" if i <= 12 else "B")
        data["screen"].append(dict(token=key, component=fingerprint(-i), held=held, prior=prior))
        data["lineage"].append(dict(token=key, plate=i, session=i, lot=i, evidence=1))
        if not held:
            data["reviews"].append(
                dict(token=key, opinions=[dict(reviewer=1, verdict="confirmed", evidence=i)])
            )
    return data


def _anchors(data):
    receipt = fingerprint(data["receipt"])
    return SHA, receipt, review.screen_digest(receipt, data["screen"]), 30


def _audit(data, *, anchors=None, clock=START):
    return review.audit(BytesIO(canonical(data)), *(anchors or _anchors(data)), now=clock)


def test_draft_reversible_classes_resource_ceiling_and_no_execution(capsys):
    assert readiness.main(["scratch-study"]) == 0
    draft = json.loads(capsys.readouterr().out)
    p = draft["protocol"]
    assert draft["status"] == "DRAFT" and draft["protocol_sha256"] == fingerprint(p)
    assert p["original_target"] == "5" and p["labels"]["classes"]["5"]["name"] == "Linear"
    assert p["background"] == 0 and p["detector_ids"] == {str(i): i + 1 for i in range(7)}
    assert p["inputs"]["validation_frames"] == 0
    params = p["proposal"]
    assert params["max_updates"] * params["batch"] == p["inputs"]["development_frames"] == 16
    assert params["max_private_bytes"] == 4 * 1024**3 and params["max_seconds"] == 600
    assert params["weights"] is params["weights_backbone"] is None
    assert not params["network_allowed"] and not params["save_weights"]
    assert not draft["training_allowed"] and not draft["evaluation_allowed"]


def test_complete_declarations_are_order_invariant_and_remain_unapproved():
    d = _make()
    result = _audit(d)
    s = result["summary"]
    assert result["status"] == "REVIEW_REQUIRED" and result["roles_assigned"] == 0
    assert not any(v for k, v in result.items() if k.endswith(("_allowed", "_granted")))
    assert not s["labels_verified"] and not s["independence_verified"]
    assert s["pending_external_review"] == 24 and s["withheld_total"] == 4116
    assert s["groups_using_known_links"] == 4140
    assert d["screen"][0]["token"] not in str(result) and SHA not in str(result)
    pins = _anchors(d)
    for field in ("screen", "lineage", "reviews"):
        d[field].reverse()
    assert _audit(d, anchors=pins) == result
    d["lineage"][0]["evidence"] = 2
    assert _audit(d, anchors=pins)["review_sha256"] != result["review_sha256"]
    d["lineage"][0]["evidence"] = None
    assert _audit(d, anchors=pins)["status"] == "HOLD"


def test_full_graph_precedes_exclusions_and_issues_are_not_added_twice():
    d = _make()
    # Candidate 1 shares a visual group with 2. A held bridge joins 2 to 13.
    d["screen"][0]["component"] = d["screen"][1]["component"]
    rows = d["lineage"]
    rows[24]["session"] = rows[1]["session"]
    rows[24]["lot"] = rows[12]["lot"]
    rows[12]["evidence"] = None
    # Another pair declares one plate in two lots. Sharing an evidence code adds no edge.
    rows[4]["plate"] = rows[5]["plate"]
    d["reviews"][0]["opinions"][0]["verdict"] = "reject"
    result = _audit(d)
    assert result["status"] == "HOLD"
    summary = result["summary"]
    assert summary["affected_candidates_by_issue"] == dict(
        technical_hold=3,
        previous_sides_connected=3,
        missing_lineage=3,
        label_review=3,
        conflicting_lots=2,
    )
    assert summary["withheld_candidates"] == 5
    assert summary["pending_external_review"] == 19
    assert summary["withheld_total"] == 4121
    assert summary["candidate_reviews"]["reject"] == 1


def test_unresolved_reviews_and_third_opinion():
    d = _make()
    votes = d["reviews"][0]["opinions"]
    votes.append(dict(reviewer=2, evidence=70, verdict="reject"))
    s = _audit(d)["summary"]
    assert s["candidate_reviews"]["disagreement"] == 1 and s["withheld_candidates"] == 1
    votes.append(dict(reviewer=3, evidence=71, verdict="uncertain"))
    assert _audit(d)["summary"]["candidate_reviews"]["uncertain"] == 1
    votes[2]["verdict"] = "confirmed"
    assert _audit(d)["status"] == "REVIEW_REQUIRED"
    d["reviews"].clear()
    assert _audit(d)["summary"]["candidate_reviews"]["missing"] == 24
    for row in d["screen"][15:]:
        row["held"] = True
    d["reviews"] = _make()["reviews"][:15]
    assert _audit(d)["status"] == "HOLD"


def test_blanks_are_unknown_and_never_a_common_key():
    d = _make()
    d["reviews"] = []
    for row in d["lineage"]:
        row.update(dict.fromkeys(study.PROVENANCE))
    summary = _audit(d)["summary"]
    assert summary["groups_using_known_links"] == summary["withheld_total"] == 4140
    assert summary["missing_lineage_fields"] == dict.fromkeys(study.PROVENANCE, 4140)
    assert summary["pending_external_review"] == 0


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["lineage"].pop(),
        lambda d: d["screen"][0].update(held=1),
        lambda d: d["screen"][0].update(prior="held"),
        lambda d: d["screen"][0].update(prior="B"),
        lambda d: d["screen"][0].update(component="invalid"),
        lambda d: d["screen"][0].update(role="validation"),
        lambda d: d["lineage"][0].update(token=fingerprint("new")),
        lambda d: d["lineage"][0].update(plate=True),
        lambda d: d["lineage"][0].update(session=0),
        lambda d: d["lineage"][0].update(lot=10**9),
        lambda d: d["reviews"].append(d["reviews"][0]),
        lambda d: d["reviews"][0].update(token=d["screen"][30]["token"]),
        lambda d: d["reviews"][0].update(opinions=[]),
        lambda d: d["reviews"][0]["opinions"][0].update(verdict="ok"),
        lambda d: d["reviews"][0]["opinions"][0].update(evidence=2),
        lambda d: d["reviews"][0]["opinions"].append(
            dict(reviewer=1, verdict="reject", evidence=43)
        ),
        lambda d: d["reviews"][0]["opinions"].extend(
            [dict(reviewer=i, verdict="confirmed", evidence=i + 60) for i in [2, 3]]
        ),
        lambda d: d["receipt"].update(retain_days=31),
        lambda d: d.update(source="other"),
        lambda d: d.update(schema="other"),
    ],
)
def test_refuse_mutation(change):
    d = _make()
    pins = _anchors(d)
    change(d)
    with pytest.raises(ValueError):
        _audit(d, anchors=pins)


def test_time_window_and_separate_bindings():
    d = _make()
    pins = _anchors(d)
    for i in range(4):
        changed = list(pins)
        changed[i] = 29 if i == 3 else "1" * 64
        with pytest.raises(ValueError):
            _audit(d, anchors=changed)
    d["lineage"] = None
    for offset, state in [(-1, "CLOCK_CONFLICT"), (30, "EXPIRED")]:
        result = _audit(d, clock=START + timedelta(days=offset))
        assert (
            result["status"] == state and "summary" not in result and not result["training_allowed"]
        )


def test_cli_coded_review_no_echo(monkeypatch, capsys):
    data = _make(datetime.now(UTC) - timedelta(days=1))
    archive, receipt, screen, _ = _anchors(data)
    args = [
        "--stdin",
        "--archive-sha256",
        archive,
        "--receipt-sha256",
        receipt,
        "--screen-sha256",
        screen,
        "--retain-days",
        "30",
    ]

    def invoke(payload, options):
        monkeypatch.setattr(readiness.sys, "stdin", SimpleNamespace(buffer=BytesIO(payload)))
        rc = readiness.main(["scratch-study", *options])
        return rc, json.loads(capsys.readouterr().out)

    code, r = invoke(canonical(data), args)
    assert code == 0 and r["status"] == "REVIEW_REQUIRED" and not r["training_allowed"]
    data["reviews"] = []
    code, r = invoke(canonical(data), args)
    assert code == 2 and r["status"] == "HOLD"
    for payload, flags in [
        (b'{"private":1,"private":2}', args),
        (b"x" * (review.LIMIT + 1), args),
        (b"[]", args),
        (b"\xff", args),
        (b"{}", args[1:]),
        (b"{}", args + ["--stdin"]),
        (b"{}", args[:-2]),
        (b"{}", args + args[-2:]),
    ]:
        assert invoke(payload, flags) == (
            2,
            {"error": "CHECK_UNAVAILABLE", "deployment_allowed": False},
        )
