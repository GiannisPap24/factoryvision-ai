"""5K.2.4–7. Exercise only generated examples and tiny invented label strings."""

import json
from io import BytesIO

import pytest
from PIL import Image
from test_dataset_builder import row as proposal_row

from factoryvision import readiness
from factoryvision.domain import training_labels as labels
from factoryvision.domain.training_sources import CR7, SYNTH
from factoryvision.inference import dataset_builder, training_cpu, training_examples
from factoryvision.inference import training_dataset as dataset

SAMPLE = "5 0.5 0.5 0.5 0.25"


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        ("", "missing_label"),
        ("1 .5 0.2 nan .2", "bad_format"),
        ("1 1e-1 .5 .1 .1", "bad_format"),
        ("5 0.2 .2 .1 -.2", "bad_format"),
        ("1 .5 .5 .5 .5 .1", "bad_format"),
        ("0 0 .5 .1 .1", "bounds"),
        ("5 0.5 0.5 0 0.2", "bounds"),
        ("5 .5 .99 .5 .03", "bounds"),
        ("05 .5 .5 .1 .1", "alias"),
        ("Linear .5 .5 .1 .1", "alias"),
        ("9 .5 .5 .1 .1", "unknown_class"),
        (SAMPLE + "\n5 .50 .5 .50 .25", "duplicate"),
        (SAMPLE + "\n" + SAMPLE.replace("5 ", "4 ", 1), "duplicate"),
        ("é", "bad_format"),
        (SAMPLE + "\x00", "bad_format"),
        ((SAMPLE + "\n") * 257, "too_many"),
        ("x" * 32769, "bad_format"),
    ],
    ids=lambda s: s[:28],
)
def test_bad_box_rows_do_not_get_repaired(line, reason):
    report = labels.review(CR7, line, 300, 120)
    assert report["category"] == "unknown" and report["issues"] == [reason]
    assert report["scratch_negative"] is report["part_decision"] is None


def test_reversible_edges_separate_classes_from_locations():
    result = labels.review(CR7, SAMPLE, 300, 120)
    assert result["category"] == "scratch"
    assert result["annotations"][0] == {
        "code": "5",
        "name": "Linear",
        "family": "scratch",
        "xyxy": ["75", "45", "225", "75"],
        "yolo": SAMPLE,
    }
    for line in ("0 .5 .5 1 1", "3 0.999999999 .5 .000000002 .2", "5 .2 .6 .01 .03"):
        record = labels.review(CR7, line, 311, 139)
        assert not record["issues"]
        assert labels.review(CR7, record["annotations"][0]["yolo"], 311, 139) == record
    multiple = labels.review(CR7, SAMPLE + "\n5 .15 .15 .12 .1", 311, 139)
    assert not multiple["issues"] and len(multiple["annotations"]) == 2
    assert labels.review(CR7, SAMPLE + "\n2 .2 .2 .1 .1", 300, 120)["issues"] == ["mixed"]
    assert labels.review(SYNTH, "Normal\nScratch", 256, 256)["issues"] == ["conflict"]
    assert labels.review(SYNTH, "scratch", 256, 256)["issues"] == ["alias"]
    assert labels.review(SYNTH, "5", 256, 256)["issues"] == ["unknown_class"]
    for title in labels.vocabulary(SYNTH)["classes"]:
        review = labels.review(SYNTH, title, 256, 256)
        assert not review["issues"] and review["scratch_negative"] is None
        assert "xyxy" not in review["annotations"][0]
    with pytest.raises(ValueError):
        labels.review(CR7, SAMPLE, True, 60)
    with pytest.raises(ValueError):
        labels.vocabulary("chukyo")
    with pytest.raises(ValueError):
        training_examples.render(SYNTH, True)


@pytest.mark.parametrize("source", [CR7, SYNTH])
@pytest.mark.parametrize("case", dataset.CASES)
def test_independent_rebuild_with_exclusions(source, case):
    build = dataset.reproduce(source, case)
    data = build["manifest"]
    digest = build["manifest_sha256"]
    assert build["reproduced"] and not build["expected_matched"]
    assert dataset.reproduce(source, case, digest)["expected_matched"]
    assert data["scope"] == "generated_only" and data["source_profile"] == source
    assert all(not v for k, v in data.items() if k.endswith(("_allowed", "_granted")))
    assert data["mapping"]["source"] == source
    assert not data["release_contents_verified"] and len(data["rows"]) == 10
    assert any("yolo" in a for r in data["rows"] for a in r["annotations"]) == (source == CR7)
    if case == "baseline":
        assert data["counts"] == dict(train=8, validation=2, excluded=0)
        assert data["status"] == "REVIEW_REQUIRED"
    else:
        assert data["status"] == "HOLD"
        ids = {r["id"] for r in data["rows"] if r["assignment"] == "excluded"}
        assert ids == ({1, 9} if case == "leakage" else {1, 2, 3, 4, 5})
        assert data["pairing"]["unmatched_annotations"] == (case == "annotations")
    data["mapping"]["version"] = "changed"
    assert dataset.fingerprint(data) != digest
    with pytest.raises(ValueError):
        dataset.reproduce(source, case, dataset.fingerprint(data))


def test_pairing_order_and_indirect_links_fail_closed():
    inventory, annotations = dataset._examples(CR7, "baseline")
    ref = dataset._assemble(CR7, inventory, annotations)
    assert ref == dataset._assemble(CR7, inventory[::-1], annotations[::-1])
    with pytest.raises(ValueError):
        dataset._assemble(CR7, inventory, annotations + annotations[:1])
    inventory[1]["parent"] = 1
    inventory[2]["session"] = 2
    annotations[0] = (1, "")
    rows = dataset._assemble(CR7, inventory, annotations)["rows"]
    assert rows[0]["issues"] == ["missing_label"]
    assert rows[1]["issues"] == rows[2]["issues"] == ["linked_hold"]
    inventory[4]["parent"] = None
    assert dataset._assemble(CR7, inventory, annotations)["rows"][4]["issues"] == ["inventory"]


def test_missing_visual_review_and_same_role_duplicate_hold_the_group():
    rows, annotations = dataset._examples(SYNTH, "baseline")
    rows[0]["similarity"] = None
    rows[2]["pixels"] = rows[1]["pixels"]
    rows[4]["role"] = "unassigned"
    rows[4]["parent"] = rows[3]["parent"]
    data = dataset._assemble(SYNTH, rows, annotations)
    assert data["counts"]["excluded"] == 5
    assert all(r["issues"] == ["inventory"] for r in data["rows"][:5])


def test_no_generated_image_can_be_accepted_as_a_proposal():
    for image in training_examples.protected_views():
        raw = BytesIO()
        image.save(raw, "PNG", compress_level=0)
        with pytest.raises(dataset_builder.Rejected, match="Generated bulk practice"):
            proposal_row(payload=raw.getvalue())
    raw = BytesIO()
    Image.new("RGB", (256, 256), "grey").save(raw, "PNG")
    assert proposal_row(payload=raw.getvalue()).record.width == 256


def test_cli_no_accidental_compute_or_echo(monkeypatch, capsys):
    monkeypatch.setattr(training_cpu, "check", lambda *a: pytest.fail("Unexpected CPU probe"))
    for args in (
        [],
        ["--source", "chukyo"],
        ["--source", CR7, "--case", "private"],
        ["--source", CR7, "--source", SYNTH],
        ["--source", CR7, "--expected-sha256", "sensitive"],
    ):
        assert readiness.main(["foundation", *args]) == 2
        assert json.loads(capsys.readouterr().out)["error"] == "CHECK_UNAVAILABLE"
    assert readiness.main(["foundation", "--source", CR7, "--case", "leakage", "--cpu-check"]) == 2
    assert "cpu" not in json.loads(capsys.readouterr().out)
    assert readiness.main(["foundation", "--source", SYNTH]) == 0
    assert json.loads(capsys.readouterr().out)["manifest"]["status"] == "REVIEW_REQUIRED"


def test_cpu_repeat_version_drift_and_failures(monkeypatch, capsys):
    args = ["foundation", "--source", CR7, "--cpu-check"]
    assert readiness.main(args) == 0
    check = json.loads(capsys.readouterr().out)["cpu"]
    assert check["status"] == "REPRODUCED" and check["runs"] == 2
    assert check["shape"] == [8, 3, 256, 256] and check["tensor_bytes"] == 6 * 1024**2
    assert not check["gpu_checked"] and not check["model_loaded"]
    expected = check["manifest_sha256"]
    with pytest.raises(ValueError):
        training_cpu.check(SYNTH, expected)
    with monkeypatch.context() as m:
        m.setattr(training_cpu.metadata, "version", lambda _: "unapproved")
        assert readiness.main(args) == 2
        assert json.loads(capsys.readouterr().out)["cpu"]["status"] == "UNAVAILABLE"
    runs = iter([("a", 1), ("b", 1)])
    monkeypatch.setattr(training_cpu, "_batch", lambda *a: next(runs))
    assert training_cpu.check(CR7, expected)["status"] == "UNAVAILABLE"

    def fail(*args):
        raise RuntimeError("sensitive path")

    monkeypatch.setattr(training_cpu, "_batch", fail)
    assert readiness.main(args) == 2
    assert "sensitive" not in capsys.readouterr().out
