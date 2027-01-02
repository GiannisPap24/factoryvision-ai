"""Run from an empty directory with the installed wheel and app extra; no research assets."""

import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
from contextlib import redirect_stdout
from dataclasses import replace
from importlib.resources import files
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import torch
import torchvision
from streamlit.testing.v1 import AppTest

import factoryvision
from factoryvision import readiness, release_pair
from factoryvision.app import dataset_versioning_example as version_example
from factoryvision.app import eligibility_report, ui
from factoryvision.app.typography import font_styles
from factoryvision.demo import NOTICE, build_demo, csv_bytes, json_bytes
from factoryvision.inference import (
    dataset_allocation,
    dataset_analytics,
    dataset_balancing,
    dataset_builder,
    dataset_import,
    dataset_labels,
    dataset_leakage,
    dataset_resolution,
    defect_memory,
    history_export,
    inspection_history,
    review,
    visual_case,
    visual_store,
)
from factoryvision.inference.batch import BatchService
from factoryvision.inference.capture_probe import pattern_png
from factoryvision.inference.metalparts import MetalPartsService
from factoryvision.inference.metalparts_feature import MetalPartsFeatureService
from factoryvision.inference.model_catalog import catalog_entries
from factoryvision.inference.model_registry import experiment_index, registry_records
from factoryvision.inference.probe_service import Refused, Scope, supervise
from factoryvision.inference.probe_store import ACTIVE, Unavailable, WorkbenchSeals, initialize
from factoryvision.inference.reporting import model_info
from factoryvision.inference.review import Decision
from factoryvision.inference.review import json_bytes as review_json
from factoryvision.inference.service import InspectionService
from factoryvision.robustness import cashew_isolated_ipc, runner
from factoryvision.robustness.contracts import Category, Kind, Parent, ParentID, Perturbation, Plan
from factoryvision.robustness.development_admission import (
    DevelopmentAdmission,
    ExecutionDenied,
    require_execution,
)
from factoryvision.robustness.reporting import json_bytes as robustness_json

assert "site-packages" in str(factoryvision.__file__)
assert files("factoryvision.app").joinpath("brand.webp").is_file()
font_assets = files("factoryvision.app").joinpath("fonts")
assert font_assets.joinpath("LICENSE.txt").is_file()
font_css = font_styles()
assert font_css.count("@font-face") == 6 and "data:font/ttf;base64," in font_css
assert "https://" not in font_css and "http://" not in font_css
assert not list(Path.cwd().iterdir()), "Smoke working directory must be empty."
connect = socket.socket.connect


def deny(*args, **kwargs):
    raise AssertionError("Installed smoke must not connect to a network.")


def local_pair(*args, **kwargs):
    # Windows asyncio IPC only: same-process listener, not an app connection.
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        listener.listen(1)
        client = socket.socket()
        connect(client, listener.getsockname())
        server, _ = listener.accept()
    return server, client


socket.socket.connect = deny
socket.socket.connect_ex = deny
socket.socketpair = local_pair


def offline_report(command):
    output = io.StringIO()
    with redirect_stdout(output):
        code = readiness.main([command])
    result = json.loads(output.getvalue())
    assert code == 0, result
    return result


# The installed wheel must contain a complete app and license inventory.
profile = offline_report("station")
assert profile["installation_status"] == "RECORD_MATCHES", profile["installation_status"]
assert profile["baseline_id"] and profile["verified_entries"] > 0
assert profile["deployment_allowed"] is False
if len(sys.argv) > 1:
    # CI supplies the actual build and the digest recorded before installation.
    wheel_file, expected_digest = sys.argv[1:]
    release = release_pair.inspect(Path(wheel_file).read_bytes(), expected_digest)
    assert release.baseline == profile["baseline_id"], "Wheel and installation disagree."
    print("PASS: release comparison accepted the wheel and matched the fresh installation.")
assert offline_report("evidence")["document_status"] == "GAPS"
aluminium = offline_report("aluminium")
assert aluminium["schema"] == "aluminium-evidence-report-v1"
assert aluminium["eligibility"] == "NOT CLEARED" and aluminium["evaluation_allowed"] is False
registry = offline_report("sources")
assert registry["schema"] == "dataset-source-registry-v1"
assert len(registry["sources"]["fraunhofer"]["checks"]) == 13
assert registry["mixing_allowed"] is False and registry["evaluation_allowed"] is False
examples = dataset_import.example(dataset_import.FIRST)
ledger = dataset_import.import_session(examples)
assert len(ledger) == 6 and not dataset_import.preview(examples, ledger).ready
assert not dataset_import.preview(dataset_import.example(dataset_import.MIXED)).ready
print("PASS: generated batch metadata, repeats and rejected batch in isolation.")
labels = dataset_labels.report(tuple(entry.sample for entry in ledger))
assert labels["summary"]["views"] == 6 and labels["summary"]["label_review_required"] == 2
assert labels["rows"][0]["category"] == "scratch" and labels["rows"][3]["category"] == "impurity"
assert all(row["scratch_negative"] is None for row in labels["rows"])
assert not labels["study_admission_allowed"]
print("PASS: versioned practice label mapping on the imported subset.")
overlap, _ = dataset_leakage.inspect(tuple(entry.sample for entry in ledger))
assert overlap["summary"]["conflicting_groups"] == 2 and len(overlap["rows"]) == 6
gallery, _ = dataset_leakage.inspect()
kept, _ = dataset_leakage.inspect(grouped=True)
assert gallery["layout_status"] == "blocked" and gallery["summary"]["conflicting_groups"] == 5
assert gallery["links"] == kept["links"] and kept["summary"]["cross_source_pairs"] == 5
assert not kept["summary"]["conflicting_groups"] and not kept["split_assignment_allowed"]
print("PASS: synthetic leakage links, blocked crossings and isolated practice groups.")
tiles, _ = dataset_resolution.inspect("tiles")
half, _ = dataset_resolution.inspect("half")
assert not tiles["source"]["within_dimension_limit"] and tiles["pixel_limit"] == 2_500_000
assert tiles["coverage"]["unique_source_pixels"] == 5_018_400 and not tiles["flags"]
assert len(tiles["views"]) == 4 and tiles["marks"]["fine"]["retained_pixels"] == 336
assert half["marks"]["fine"]["lost_in_covered_area"] == 336
assert half["flags"] == ["changed_detail"] and not half["study_admission_allowed"]
print("PASS: generated resolution limits, complete tile coverage and lost fine detail.")
balance = dataset_balancing.report()
repeated = dataset_balancing.report(repeats=True)
assert balance["development"]["eligible_plates"] == 12
assert repeated["development"]["eligible_views"] == 22
assert repeated["evaluation"] == balance["evaluation"]
assert (
    repeated["development"]["weighted"][0]["probability"]
    == (balance["development"]["weighted"][0]["probability"])
)
unassigned = dataset_balancing.imported(tuple(entry.sample for entry in ledger))
assert unassigned["distinct_plates"] == 4 and not unassigned["weights_available"]
print("PASS: development plate weights, repeat invariance and unassigned practice imports.")
assert dataset_allocation.report(dataset_allocation.draft())["conflicts"] == ["V01", "V09"]
receipt = dataset_allocation.locked(dataset_allocation.lock(dataset_allocation.example()))
allocation = receipt["plan"]
assert allocation["counts"][dataset_allocation.HOLD] == {"groups": 3, "plates": 4, "views": 5}
assert allocation["layout"]["V01"] == allocation["layout"]["V04"] == "Development"
assert not allocation["evaluation_allowed"]
assert not dataset_allocation.imported(tuple(entry.sample for entry in ledger))["can_lock"]
print("PASS: practice group lock, exclusions and independent evaluation restrictions.")
analytics = dataset_analytics.locked(dataset_allocation.lock(dataset_allocation.example())).report()
assert analytics["allocation_sha256"] == receipt["plan_sha256"]
assert analytics["shared_plates"] == [7, 10] and analytics["totals"]["plates"] == 11
assert analytics["totals"]["variant_views"] == 1 and not analytics["evaluation_allowed"]
subset = dataset_analytics.imported(tuple(entry.sample for entry in ledger)).report()
assert subset["totals"]["plates"] == 4 and subset["totals"]["sessions"] is None
print("PASS: practice analytics reconcile distinct plates and preserve unknown import counts.")
assert version_example.rehearse(version_example.CLEAN)[-1].total == 6
try:
    version_example.rehearse(version_example.MAPPING)
except dataset_builder.Rejected:
    pass
else:
    raise AssertionError("A changed label mapping must block recovery.")
print("PASS: offline version replay detects changed mapping records.")
with redirect_stdout(io.StringIO()) as eligibility_output:
    assert (
        readiness.main(["eligibility", "--source", "fraunhofer", "--purpose", "calibration"]) == 0
    )
eligibility = json.loads(eligibility_output.getvalue())
assert eligibility["decision"] == "NOT CLEARED" and eligibility["open_checks"] == 14
assert not eligibility["5f_b_allowed"] and not eligibility["calibration_allowed"]
assert eligibility_report.render("chukyo", "development", greek=True).startswith(b"%PDF-")
print("PASS: installed scientific eligibility report keeps source admission blocked.")
assert len(offline_report("integration")["scenarios"]) == 4
# Start via the installed entry point so Windows spawn imports just the worker.
recovery = subprocess.run(
    [sys.executable, "-I", "-B", "-m", "factoryvision.maintenance", "restart"],
    capture_output=True,
    check=True,
    timeout=90,
)
outcomes = json.loads(recovery.stdout)
assert [case["outcome"] for case in outcomes["scenarios"]] == [
    "manual_no_commit",
    "receipt_mismatch_hold",
    "manual_reconciliation",
]
assert not outcomes["deployment_allowed"]
print("PASS: abrupt sender exits kept synthetic handoffs on manual hold.")
for command in ("notices", "supervisor"):
    process = subprocess.run(
        [sys.executable, "-I", "-B", "-m", "factoryvision.maintenance", command],
        capture_output=True,
        check=True,
        timeout=120,
    )
    result = json.loads(process.stdout)
    assert not result["deployment_allowed"]
    if command == "notices":
        assert result["status"] == "INVENTORY_MATCH"
        assert len(result["components"]) == 49 and result["matching_notices"] == 166
        assert result["without_notice"] == 1 and result["redistribution_review_required"]
    else:
        assert len(result["scenarios"]) == 5 and not result["supervisor_retained"]
        assert not result["automatic_resume"]
        assert not any(row["replayed_requests"] for row in result["scenarios"])
print("PASS: installed runtime notices and five synthetic supervisor exits.")
assert not list(Path.cwd().iterdir())
print("PASS: installed app record, offline evidence checks and simulated handoffs.")

# Exercise the packaged CPU operator as well as importing the Python modules.
assert torch.version.cuda is None and torch.version.hip is None
boxes = torch.tensor([[0.0, 0.0, 1.0, 1.0], [0.0, 0.0, 1.0, 1.0], [2.0, 2.0, 3.0, 3.0]])
kept = torchvision.ops.nms(boxes, torch.tensor([0.9, 0.8, 0.7]), 0.5)
assert kept.tolist() == [0, 2]
print("PASS: native torchvision CPU NMS suppressed only the overlapping box.")

for module in (runner, cashew_isolated_ipc):
    assert "site-packages" in str(module.__file__)
plan = Plan(
    Category.CASHEW,
    (Parent(ParentID.FIRST, 10, 10),),
    (Perturbation(Kind.IDENTITY), Perturbation(Kind.BRIGHTNESS, 1.1)),
)
diagnostic = runner.run(plan)
assert diagnostic.attempted_units == 4
assert robustness_json(diagnostic) == robustness_json(runner.run(plan))
try:
    require_execution(DevelopmentAdmission())
except ExecutionDenied:
    pass
else:
    raise AssertionError("Real development execution must remain denied.")
isolated = cashew_isolated_ipc.IsolatedCashewProbe().run()
payload = json.loads(cashew_isolated_ipc.json_bytes(isolated))
assert payload["run_status"] == "complete" and payload["model_execution"] == "not_run"
assert isolated.isolation.charged == 5 and len(isolated.observations) == 5
assert not list(Path.cwd().iterdir()), "Synthetic robustness must not persist files."
print("PASS: installed synthetic runner, denied real admission and five isolated IPC attempts.")
engine = BatchService(
    InspectionService(Path.cwd()),
    MetalPartsService(Path.cwd()),
    MetalPartsFeatureService(Path.cwd()),
)
entries = catalog_entries(engine)
assert len(entries) == 6 and not any(row.available for row in entries)
registry = registry_records(engine)
assert len(registry) == 6 and all(not row.catalog.available for row in registry)
assert [row.status for row in experiment_index()[-2:]] == ["BLOCKED", "INCONCLUSIVE"]
demo = build_demo()
demo_document = json.loads(json_bytes(demo.report))
assert demo_document["inference_executed"] is False
assert all(
    row["notice"] == NOTICE and not row["inference_executed"] for row in demo_document["rows"]
)
quality = subprocess.run(
    [sys.executable, "-m", "factoryvision", "check-input", "--stdin"],
    input=demo.images[0],
    capture_output=True,
    check=True,
)
quality_report = json.loads(quality.stdout)
assert quality_report["accepted"] and quality_report["pixels"] == 384 * 320
assert quality_report["inference_executed"] is False
with tempfile.TemporaryDirectory(dir=Path.cwd()) as scratch:
    # Fabricated metadata only. The temporary root never contains user records.
    root = Path(scratch)
    method = model_info("metalparts", "metalparts_autoencoder")
    sample = inspection_history.Measurement(
        "Image 001", method.model_id, 0.125, None, None, method.registered_artifact_sha256, 1.0
    )
    fixture = inspection_history.Run(
        "a" * 32, "2026-01-01T00:00:00.000000+00:00", "metalparts", "Batch", (sample,), rejected=1
    )
    inspection_history.append(root, fixture)
    filtered = inspection_history.browse(root, prefix="aaaa", issue="rejected")
    assert filtered.runs == (fixture,)
    export = history_export.build(root, filtered, fixture.run_id)
    assert json.loads(export.json_bytes)["runs"][0]["run_id"] == fixture.run_id
    assert export.csv_bytes.count(b"inspection-history-v1") == 1
    latest = replace(fixture, run_id="b" * 32, recorded="2026-01-02T00:00:00.000000+00:00")
    inspection_history.append(root, latest)
    previous, truncated = inspection_history.recent_before(
        root, category=latest.category, before=latest.recorded
    )
    assert previous == (fixture,) and not truncated
    query, prior = defect_memory.saved((latest, fixture))
    assert defect_memory.nearest(query, (prior,)).matches[0].gap == 0
    evidence = review.Evidence(
        review.run_id(),
        sample.image_id,
        latest.category,
        sample.model_id,
        sample.score,
        None,
        None,
        sample.artifact,
    )
    observed = review.revise(
        review.ReviewRecord(evidence), review.Decision.NEEDS_FURTHER_REVIEW, "", review.utc_now()
    )
    (imported,) = defect_memory.read_reviews([review.json_bytes((observed,))])
    assert imported.decision == observed.decision and imported.threshold is None
    print("PASS: installed Defect Memory reading local scores and a fabricated review.")
    pixels = SimpleNamespace(
        original=np.zeros((256, 256, 3), dtype=np.uint8),
        spatial=np.ones((32, 32), dtype=np.float32),
        score=sample.score,
        model_id=sample.model_id,
        threshold=None,
        above_threshold=None,
        artifact_sha256=sample.artifact,
    )
    draft = visual_case.prepare(
        observed, "Upload", pixels, box=(25, 25, 75, 75), tag=visual_case.FOLLOW_UP, part=1, setup=2
    )
    visual_store.expire(root)
    assert not (root / visual_store.FILE).exists()
    key = visual_store.save(root, draft, permitted=True)
    inventory = visual_store.inventory(root)
    assert visual_store.load(root, inventory.token, key) == draft
    assert visual_store.load_grids(root, inventory.token, [key]) == {key: draft.grid}
    visual_store.pin(root, inventory.token, key, confirmed=True)
    renewed = visual_store.inventory(root)
    assert renewed.entries[0].photo_until == inventory.entries[0].photo_until
    visual_store.remove(root, renewed.token, key, confirmed=True)
    assert not visual_store.inventory(root).entries
    print("PASS: installed visual case save, read, pin and confirmed removal.")
    print("PASS: installed filtered history and scalar exports with a temporary fixture.")
    probe_cli = [
        sys.executable,
        "-m",
        "factoryvision",
        "capture-probe",
        "--journal",
        str(Path(scratch) / "probe.db"),
    ]
    identity = json.loads(subprocess.check_output([*probe_cli, "init"]))["journal_id"]
    submitted = json.loads(subprocess.check_output([*probe_cli, "run", identity, "1", "dim"]))
    assert submitted["state"] == "succeeded" and submitted["luma_mean"] == 96
    assert json.loads(subprocess.check_output([*probe_cli, "status", identity, "1"])) == submitted
    ledger = Path(scratch) / "separate.sqlite3"
    seal = Path(scratch) / "separate.sqlite3-seal"
    receipt = Path(scratch) / "isolated-profile-anchor"
    seals = WorkbenchSeals(seal, receipt)
    owner_id = initialize(ledger, checkpoint=seals)
    # Preserve the empty state of this disposable fixture for a joint rollback.
    guard = ledger.with_name(ledger.name + "-guard")
    initial = {file: file.read_bytes() for file in (ledger, guard, seal)}
    frame = pattern_png("dim")
    access = Scope(1, ("dim",), frames=True)
    with supervise(ledger, owner_id, checkpoint=seals, scope=access) as owner:
        assert owner.submit(1, "dim", frame=frame).state == "reserved"
        deadline = time.monotonic() + 12
        while (result := owner.status(1)).state in ACTIVE:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        assert result.state == "succeeded" and result.luma == submitted["luma_mean"]
        assert owner.submit(1, "dim", frame=frame) == result
    with supervise(ledger, owner_id, checkpoint=seals, scope=Scope()) as reopened:
        assert reopened.status(1) == result
        try:
            reopened.submit(2, "dim")
        except Refused as refused:
            assert str(refused) == "forbidden"
        else:
            raise AssertionError("Reader could dispatch")
    current_receipt = receipt.read_bytes()
    print(
        "PASS: installed synthetic worker, matched seals, repeat submission and read-only access."
    )
    for file, data in initial.items():
        file.write_bytes(data)
    try:
        with supervise(ledger, owner_id, checkpoint=seals, scope=Scope()):
            raise AssertionError("A known request disappeared without blocking the log")
    except Unavailable:
        assert all(file.read_bytes() == data for file, data in initial.items())
    assert receipt.read_bytes() == current_receipt
    print("PASS: installed synthetic journal refused a joint rollback in the same process.")
    # A new interpreter cannot rely on the current process's remembered prefix.
    test_restart = """
import sys
from pathlib import Path
from factoryvision.inference.probe_store import Unavailable, WorkbenchSeals, open_store
try:
    with open_store(Path(sys.argv[1]), sys.argv[2],
                    checkpoint=WorkbenchSeals(Path(sys.argv[3]), Path(sys.argv[4]))):
        raise AssertionError("Restart accepted a rolled back journal")
except Unavailable:
    pass
"""
    subprocess.run(
        [sys.executable, "-I", "-B", "-c", test_restart, ledger, owner_id, seal, receipt],
        check=True,
        timeout=15,
    )
    print("PASS: installed synthetic journal refused a joint rollback after restart.")
assert csv_bytes(demo.report) == csv_bytes(build_demo().report)
os.environ["LOCALAPPDATA"] = str(Path.cwd().parent)
app = AppTest.from_file(ui.__file__, default_timeout=15).run()
assert not app.exception
app.selectbox("workspace_page").set_value("Model Catalog").run()
assert not app.exception and app.error and app.table
app.selectbox(key="registry_category").set_value("pcb1").run()
assert not app.exception and any("BLOCKED" in text.value for text in app.text)
app.selectbox("workspace_page").set_value("Synthetic demo").run()
assert not app.exception and any(NOTICE in warning.value for warning in app.warning)
next(button for button in app.button if button.label == "Capture diagnostics").click().run()
assert not app.exception
opening = app.session_state["fv_diagnostics_job"]
deadline = time.monotonic() + 5
while opening.snapshot().busy and time.monotonic() < deadline:
    time.sleep(0.01)
app.run()
assert not app.exception and not app.error and not opening.snapshot().busy
assert any(b.label == "Run checks" and not b.disabled for b in app.button)
assert not Path(".factoryvision/diagnostics").exists()
assert not Path(".factoryvision-recovery").exists()
next(button for button in app.button if button.label == "Back to demo").click().run()
next(button for button in app.button if button.label == "Generate synthetic demo").click().run()
assert not app.exception and len(app.get("download_button")) == 4
assert app.session_state["synthetic_demo"][2] == json_bytes(demo.report)
app.radio("demo_motion_case").set_value("Moves with part").run()
assert not app.exception and any("Consistent with part motion" in m.value for m in app.markdown)
assert any("4 of 6 frames counted" in c.value for c in app.caption)
assert any("Reason or region" in t.value.columns for t in app.table)
app.slider("demo_motion_tilt").set_value(7).run()
assert not app.exception and any("Consistent with part motion" in m.value for m in app.markdown)
app.radio("demo_motion_check").set_value("Hidden").run()
assert not app.exception and any("Alignment unavailable" in m.value for m in app.markdown)
assert app.session_state["synthetic_demo"][2] == json_bytes(demo.report)
next(w for w in app.selectbox if w.label == "Human decision").set_value(
    Decision.NEEDS_FURTHER_REVIEW
)
next(w for w in app.text_area if w.label == "Review note (optional)").set_value(
    "Installed synthetic review"
)
next(button for button in app.button if button.label == "Save human review").click().run()
assert not app.exception
reviews = app.session_state["fv_review_demo_bundle"].records
assert reviews[0].decision == Decision.NEEDS_FURTHER_REVIEW
assert reviews[0].evidence.score is None and reviews[1].history == ()
saved_review = review_json(reviews)
app.radio("demo_memory_pattern").set_value("Open ring").run()
assert not app.exception and any("92.5% overlap" in m.value for m in app.markdown)
next(b for b in app.button if b.label == "Flag C1 for follow-up").click().run()
app.toggle("demo_memory_only").set_value(True).run()
assert app.session_state["demo_memory_flags"] == ("C1",)
app.radio("demo_memory_retrieval").set_value("Earlier maps").run()
assert any("3 earlier parts with shared signal" in m.value for m in app.markdown)
app.toggle("demo_memory_study").set_value(True).run()
assert not app.exception and len(app.selectbox("demo_memory_study_item").options) == 18
app.toggle("demo_region_intensity").set_value(True).run()
app.selectbox("demo_region_trace").set_value(0).run()
assert not app.exception and any("5 of 6 frames included" in c.value for c in app.caption)
assert not app.exception and len(app.get("download_button")) == 4
assert app.session_state["synthetic_demo"][2] == json_bytes(demo.report)
assert review_json(app.session_state["fv_review_demo_bundle"].records) == saved_review
assert any(e.label == "Review timeline" for e in app.expander)
app.selectbox[0].set_value("MetalParts (experimental)").run()
assert "synthetic_demo" not in app.session_state
assert "fv_review_demo_bundle" not in app.session_state
assert "demo_motion_case" not in app.session_state
assert "demo_memory_flags" not in app.session_state
assert "demo_memory_pattern" not in app.session_state
assert "demo_memory_retrieval" not in app.session_state
assert "demo_memory_study" not in app.session_state
app.selectbox("workspace_page").set_value("Reports").run()
assert not app.exception and any("€119.60" in m.value for m in app.markdown)
assert not app.get("download_button")
next(w for w in app.checkbox if w.label == "Compare with a second scenario").check().run()
assert not app.exception and any("€30.40 lower" in m.value for m in app.markdown)
assert [d.label for d in app.get("download_button")] == ["Download hypothetical comparison"]
app.toggle("shift_ranges").set_value(True).run()
assert not app.exception and any("Either scenario" in m.value for m in app.markdown)
app.selectbox("workspace_page").set_value("Image inspection").run()
for name, action in (("reference", "Use as reference"), ("dim", "Record reading")):
    app.file_uploader[0].set_value((name + ".png", pattern_png(name), "image/png")).run()
    next(b for b in app.button if b.label == action).click().run()
    assert not app.exception
assert list(app.table[0].value["Change in brightness"]) == ["0.00", "-32.00"]
assert [d.label for d in app.get("download_button")] == ["Download readings JSON"]
assert next(b for b in app.button if b.label == "Run MetalParts inspection").disabled
app.selectbox[0].set_value("Cashew").run()
assert "capture_series" not in app.session_state
assert not app.exception and not app.get("download_button")
assert next(b for b in app.button if b.label == "Run inspection").disabled
app.selectbox("workspace_page").set_value("Batch inspection").run()
assert "capture_series" not in app.session_state
assert not Path(".factoryvision").exists() and not Path(".factoryvision-recovery").exists()
assert not app.exception and not app.get("download_button")
print(
    "PASS: installed six-model catalog, missing artifacts, demo, human review, exports and resets."
)
