"""Only disposable wheel-shaped archives. No candidate code runs."""

import base64
import hashlib
import io
import json
import sqlite3
import tempfile
import zipfile
from contextlib import closing

import pytest

from factoryvision import maintenance, update_drill
from factoryvision import release_pair as pair
from factoryvision import station_check as checks


def pin(data):
    return hashlib.sha256(data).hexdigest()


def wheel(extra=None, *, omit=None, damage=None):
    files = {name: b"old" for name in sorted(checks.REQUIRED | pair._HEADERS)}
    files["factoryvision/not_loaded.py"] = b"raise RuntimeError('must never be run')"
    if omit:
        files.pop(omit)
    files.update(extra or {})
    buf = io.BytesIO()
    lines = []
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)
            value = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip("=")
            lines.append(f"{name},sha256={value},{len(data)}")
        lines.append(pair._RECORD + ",,")
        if damage:
            damage(lines)
        z.writestr(pair._RECORD, "\n".join(lines))
    return buf.getvalue()


def package(*args, **kwargs):
    data = wheel(*args, **kwargs)
    return pair.inspect(data, pin(data))


def test_accessibility_helper_is_part_of_the_release_identity():
    helper = "factoryvision/app/widget_accessibility.js"
    old = package({helper: b"// original"})
    new = package({helper: b"// changed"})
    change = pair.compare(old, new)
    assert change["changed"] == 1
    assert change["status"] == "REVIEW_REQUIRED"
    assert change["previous_id"] != change["candidate_id"]
    assert not change["packages_executed"] and not change["deployment_allowed"]


@pytest.fixture
def releases():
    return package(), package(
        {"factoryvision/new.py": b"new", "factoryvision/app/ui.py": b"new"},
        omit="factoryvision/not_loaded.py",
    )


def test_compare_and_rehearse_all_paths(tmp_path, releases, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    previous, candidate = releases
    (tmp_path / "previous.whl").write_bytes(previous.data)
    (tmp_path / "candidate.whl").write_bytes(candidate.data)
    args = ["--previous", previous.fingerprint, "--candidate", candidate.fingerprint]
    assert maintenance.main(["compare", *args]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["added"] == result["removed"] == result["changed"] == 1
    assert result["candidate_id"] != result["previous_id"]
    assert maintenance.main(["update-drill", *args]) == 0
    audit = json.loads(capsys.readouterr().out)
    assert audit["comparison"] == result
    assert not audit["deployment_allowed"] and not audit["packages_executed"]
    assert not audit["active_installation_changed"]
    assert {s["scenario"]: s["outcome"] for s in audit["scenarios"]} == {
        "operator_rollback": "rolled_back",
        "interrupted_switch": "prepared",
        "unconfirmed_restart": "rolled_back",
        "damaged_candidate": "rolled_back",
        "changed_records": "hold",
        "lost_backup": "hold",
        "damaged_previous": "hold",
    }
    assert audit["scenarios"][0]["history"] == ["prepared", "trial", "accepted", "rolled_back"]
    assert audit["scenarios"][1]["history"] == ["prepared"]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["candidate.whl", "previous.whl"]
    assert pair.load(previous.fingerprint, candidate.fingerprint) == releases
    assert maintenance.main(["update-drill", *args[:-1], "0" * 64]) == 2
    assert json.loads(capsys.readouterr().out)["error"] == "CHECK_UNAVAILABLE"


@pytest.mark.parametrize(
    "name",
    [
        "factoryvision/inference/model_registry.py",
        "factoryvision/robustness/example.py",
        "factoryvision/InFerence/other.py",
        "factoryvision/app/model_cards/example.md",
        "factoryvision/app/fonts/LICENSE.txt",
        pair._INFO + "WHEEL",
        pair._INFO + "licenses/LICENSE",
    ],
)
def test_protected_or_same_build_cannot_enter_trial(name):
    old = package()
    new = package({name: b"change"})
    assert pair.compare(old, new)["status"] == "PROTECTED_CHANGE"
    assert pair.compare(old, old)["status"] == "SAME_BUILD"
    with pytest.raises(ValueError):
        update_drill.report(old, new)
    with pytest.raises(ValueError):
        update_drill.report(old, old)


@pytest.mark.parametrize(
    "name",
    [
        "outside.py",
        "factoryvision/NUL.py",
        "factoryvision/../other.py",
        "factoryvision//x.py",
        "factoryvision/app:UI.py",
        "factoryvision/model.pt",
        "factoryvision/app/other.js",
        "factoryvision/other/widget_accessibility.js",
        "factoryvision/APp/UI.py",
        "factoryvision/__pycache__/x.py",
        "factoryvision/something.pth",
        "factoryvision/x\\test.py",
    ],
)
def test_reject_extras_before_extracting(name):
    with pytest.raises(ValueError):
        package({name: b"unknown"})


@pytest.mark.parametrize(
    "damage",
    [
        lambda lines: lines.pop(0),
        lambda lines: lines.append(lines[0]),
        lambda lines: lines.pop(),
        lambda lines: lines.__setitem__(0, lines[0][:-1] + "7"),
        lambda lines: lines.append("bad,name,here"),
    ],
)
def test_invalid_record(damage):
    with pytest.raises(ValueError):
        package(damage=damage)


def test_truncated_oversized_and_missing_required(monkeypatch):
    with pytest.raises(ValueError):
        package(omit="factoryvision/readiness.py")
    with pytest.raises(ValueError):
        pair.inspect(b"not-a-wheel", pin(b"not-a-wheel"))
    monkeypatch.setattr(checks, "MAX_TOTAL", 4)
    with pytest.raises(ValueError):
        package()


def test_no_stale_transactions_or_reuse_of_changed_data(tmp_path, releases):
    trial = update_drill._Trial(tmp_path, *releases)
    with pytest.raises(ValueError):
        trial.move("accepted")
    assert trial.move("trial") == "trial"
    with pytest.raises(ValueError):
        trial.move("trial")
    assert trial.move("accepted") == "accepted"
    (tmp_path / "records.json").write_bytes(b"new")
    assert trial.recover() == "hold"
    assert trial.move("rolled_back") == "hold"
    assert (tmp_path / "records.json").read_bytes() == b"new"
    assert trial.history() == ["prepared", "trial", "accepted"]


def test_invalid_selector_state(tmp_path, releases):
    trial = update_drill._Trial(tmp_path, *releases)
    with closing(sqlite3.connect(tmp_path / "selector.db")) as db:
        db.execute("INSERT INTO history VALUES(2, 'accepted')")
        db.commit()
    with pytest.raises(ValueError):
        trial.recover()


def test_mapped_or_unknown_drive_is_refused_before_any_file_io(monkeypatch, tmp_path):
    monkeypatch.setattr(checks, "_local_drive", lambda _: False)
    monkeypatch.setattr(checks, "_plain", lambda _: pytest.fail("No metadata reads"))
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    with pytest.raises(ValueError):
        pair.load("a" * 64, "b" * 64)
    with pytest.raises(ValueError):
        checks.trial_root()


def test_truncated_selector_cannot_restore_an_old_phase(tmp_path, releases):
    trial = update_drill._Trial(tmp_path, *releases)
    trial.move("trial")
    with closing(sqlite3.connect(tmp_path / "selector.db")) as db:
        db.execute("DELETE FROM history WHERE seq=2")
        db.commit()
    with pytest.raises(ValueError):
        trial.recover()


@pytest.mark.parametrize(
    ("observed", "status", "code"),
    [
        ("candidate", "BASELINE_MATCHES", 0),
        ("previous", "BASELINE_MISMATCH", 2),
        ("other", "BASELINE_MISMATCH", 2),
        ("unverified", "PROFILE_MISMATCH", 2),
    ],
)
def test_verify_requires_target_installation(observed, status, code, monkeypatch, releases, capsys):
    a, b = releases
    ids = {"candidate": b.baseline, "previous": a.baseline, "other": "0" * 64, "unverified": None}

    def station(expected):
        assert expected == b.baseline
        return {"baseline_id": ids[observed], "installation_status": status, "verified_entries": 23}

    monkeypatch.setattr(checks, "report", station)
    monkeypatch.setattr(pair, "load", lambda *_: releases)
    assert (
        maintenance.main(
            [
                "verify",
                "--target",
                "candidate",
                "--previous",
                a.fingerprint,
                "--candidate",
                b.fingerprint,
            ]
        )
        == code
    )
    result = json.loads(capsys.readouterr().out)
    assert result["observed"] == observed and not result["deployment_allowed"]
    with pytest.raises(ValueError):
        pair.verify(a, a, "previous")
