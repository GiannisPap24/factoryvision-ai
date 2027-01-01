"""6C preview contracts. Use synthetic files only, with no machine setup or GUI."""

import hashlib
import io
import json
import subprocess
import sys
import zipfile
from types import SimpleNamespace

import pytest
from scripts.windows_setup import __main__ as wizard
from scripts.windows_setup import build, install, station
from test_update_drill import wheel

from factoryvision import release_pair, runtime_notices, station_check


def sample_package(tmp_path, monkeypatch, extra=None):
    data = wheel(extra)
    path = tmp_path / build.WHEEL
    path.write_bytes(data)
    monkeypatch.setattr(build, "ROOT", tmp_path)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for name in archive.namelist():
            if name.startswith("factoryvision/"):
                member = tmp_path / "src" / name
                member.parent.mkdir(parents=True, exist_ok=True)
                member.write_bytes(archive.read(name))
    return path, hashlib.sha256(data).hexdigest()


def test_package_matches_reviewed_source_without_import(tmp_path, monkeypatch):
    path, digest = sample_package(tmp_path, monkeypatch)
    data, baseline = build.checked_wheel(path, digest)
    assert data == path.read_bytes() and len(baseline) == 64
    with pytest.raises(ValueError):
        build.checked_wheel(path, "0" * 64)


@pytest.mark.parametrize("change", ["different", "missing", "extra"])
def test_wheel_and_checkout_must_agree(tmp_path, monkeypatch, change):
    path, digest = sample_package(tmp_path, monkeypatch)
    module = tmp_path / "src" / "factoryvision" / "not_loaded.py"
    if change == "different":
        module.write_bytes(b"edited")
    elif change == "missing":
        module.unlink()
    else:
        module.with_name("additional.py").write_bytes(b"new")
    with pytest.raises(ValueError):
        build.checked_wheel(path, digest)


def test_matching_source_still_requires_distribution_privacy(tmp_path, monkeypatch):
    example = "/".join(("C:", "Users", "sample", "receipt.txt"))
    path, digest = sample_package(
        tmp_path, monkeypatch, {"factoryvision/test.txt": example.encode()}
    )
    with pytest.raises(ValueError):
        build.checked_wheel(path, digest)


def test_setup_resources_use_an_explicit_allowlist():
    assert set(build.RESOURCES) == {
        "LICENSE",
        "Guide.md",
        "uv.lock",
        "pyproject.toml",
        "station.py",
    }
    for path in build.RESOURCES.values():
        assert path.is_file() and path.resolve().is_relative_to(build.ROOT)
    assert (
        f"factoryvision_ai-{station_check.PROFILE['factoryvision-ai']}-py3-none-any.whl"
        == build.WHEEL
    )


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    bundle = tmp_path / "Bundle"
    bundle.mkdir()
    (tmp_path / "Station").mkdir()
    (tmp_path / "App").mkdir()
    (tmp_path / "Runtime").mkdir()
    data = wheel()
    digest = hashlib.sha256(data).hexdigest()
    baseline = release_pair.inspect(data, digest).baseline
    (bundle / build.WHEEL).write_bytes(data)
    (bundle / "build.txt").write_text(f"{digest}\n{baseline}\n", encoding="ascii")
    monkeypatch.setattr(station, "BUNDLE", bundle)
    monkeypatch.setattr(station, "HOME", tmp_path)
    monkeypatch.setattr(
        station,
        "sys",
        SimpleNamespace(
            prefix=str(tmp_path / "App"),
            base_prefix=str(tmp_path / "Runtime"),
            flags=SimpleNamespace(isolated=1),
        ),
    )
    profile = dict(
        installation_status="BASELINE_MATCHES",
        baseline_id=baseline,
        verified_entries=229,
        deployment_allowed=False,
    )
    notices = dict(
        status="INVENTORY_MATCH",
        components=[{}] * 49,
        matching_notices=166,
        without_notice=1,
        deployment_allowed=False,
    )

    def verify(expected):
        assert expected == baseline
        return profile

    monkeypatch.setattr(station_check, "report", verify)
    monkeypatch.setattr(runtime_notices, "report", lambda: notices)
    return profile, notices


def test_preflight_has_no_deployment_authority(tmp_path, prepared):
    report = station.verify()
    assert report["verified_entries"] == 229
    assert report["notice_gaps"] == 1
    assert not report["deployment_allowed"]
    assert not list((tmp_path / "Station").iterdir())
    assert not (tmp_path / "Bundle" / "verified.json").exists()


@pytest.mark.parametrize(
    "index,key,value",
    [
        (0, "installation_status", "BASELINE_MISMATCH"),
        (0, "baseline_id", "d" * 64),
        (0, "verified_entries", 0),
        (0, "deployment_allowed", True),
        (1, "status", "REVIEW_ENVIRONMENT"),
        (1, "components", []),
        (1, "matching_notices", 164),
        (1, "without_notice", 2),
        (1, "deployment_allowed", True),
    ],
)
def test_verification_stops_on_drift(prepared, index, key, value):
    prepared[index][key] = value
    with pytest.raises(ValueError):
        station.verify()


def test_launch_requires_completed_install_report(tmp_path, prepared):
    path = tmp_path / "Bundle" / "verified.json"
    with pytest.raises(OSError):
        station.approved_install()
    result = {**station.verify(), "cpu_nms": "PASS"}
    path.write_text(json.dumps(result), encoding="ascii")
    assert station.approved_install() == result
    for field in ("cpu_nms", "station_baseline", "wheel_sha256"):
        path.write_text(json.dumps({**result, field: "different"}), encoding="ascii")
        with pytest.raises(ValueError):
            station.approved_install()


def test_verify_rechecks_packaged_wheel(prepared, tmp_path):
    station.verify()
    (tmp_path / "Bundle" / build.WHEEL).write_bytes(b"changed")
    with pytest.raises(ValueError):
        station.verify()


def test_unexpected_interpreter_stops_before_launch(prepared, monkeypatch):
    monkeypatch.setattr(station, "sys", sys)
    with pytest.raises(ValueError):
        station.verify()


def test_unexpected_base_runtime_is_not_an_isolated_install(prepared, tmp_path):
    station.sys.base_prefix = str(tmp_path / "other")
    with pytest.raises(ValueError):
        station.verify()


def test_pinned_inputs_and_offline_environment(tmp_path, monkeypatch):
    example = tmp_path / "archive.zip"
    example.write_bytes(b"fixture")
    assert install.checked_bytes(example, hashlib.sha256(b"fixture").hexdigest()) == b"fixture"
    with pytest.raises(ValueError):
        install.checked_bytes(example, "d" * 64)
    for name, pin in (("pyproject.toml", install.PROJECT), ("uv.lock", install.LOCK)):
        raw = build.RESOURCES[name].read_bytes().replace(b"\r\n", b"\n")
        assert install.configuration(raw, pin) == raw
        assert install.configuration(raw.replace(b"\n", b"\r\n"), pin) == raw
        with pytest.raises(ValueError):
            install.configuration(raw + b"changed", pin)
    for name in ("UV_NO_BUILD", "UV_INDEX", "PYTHONPATH", "PIP_CONFIG_FILE", "VIRTUAL_ENV"):
        monkeypatch.setenv(name, "untrusted")
    env = install.environment(tmp_path, tmp_path / "cache")
    assert "untrusted" not in env.values()
    assert env["UV_OFFLINE"] == "1"
    assert env["UV_PYTHON_DOWNLOADS"] == "never"
    assert env["UV_PROJECT_ENVIRONMENT"] == str(tmp_path / "App")


def test_install_never_replaces_any_existing_home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(install.shutil, "disk_usage", lambda _: SimpleNamespace(free=6 * 1024**3))
    home = tmp_path / install.NAME
    home.mkdir()
    for name in (None, "keep.txt"):
        if name:
            (home / name).write_bytes(b"existing")
        with pytest.raises(FileExistsError):
            install.provision((b"", {}, None, None), False, lambda _: None)
    assert [p.name for p in home.iterdir()] == ["keep.txt"]
    assert (home / "keep.txt").read_bytes() == b"existing"


def test_space_failure_before_claim(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(install.shutil, "disk_usage", lambda _: SimpleNamespace(free=1024))
    with pytest.raises(ValueError):
        install.provision((b"", {}, None, None), False, lambda _: None)
    assert not list(tmp_path.iterdir())


@pytest.fixture
def rehearsal(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "unused"))
    monkeypatch.setattr(build, "ROOT", tmp_path)
    monkeypatch.setattr(install.shutil, "disk_usage", lambda _: SimpleNamespace(free=6 * 1024**3))
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, "w") as package:
        package.writestr("python.exe", b"fixture only")
    resources = {"build.txt": b"a" * 64 + b"\n" + b"b" * 64 + b"\n"}
    return archive.getvalue(), resources, tmp_path / "uv.exe", tmp_path / "cache"


def test_offline_order_and_exclusive_receipt(tmp_path, rehearsal, monkeypatch):
    calls = []
    report = {
        "wheel_sha256": "a" * 64,
        "station_baseline": "b" * 64,
        "cpu_nms": "PASS",
        "deployment_allowed": False,
    }

    def run(cmd, **kwargs):
        calls.append(cmd)
        assert kwargs["timeout"] == 600 and kwargs["check"]
        assert kwargs["env"]["UV_OFFLINE"] == "1"
        assert kwargs["cwd"].is_relative_to(tmp_path / ".tmp")
        receipt = kwargs["cwd"] / "verified.json"
        assert receipt.exists() == (cmd[-1] == "--verify")
        return SimpleNamespace(stdout=json.dumps(report))

    monkeypatch.setattr(subprocess, "run", run)
    stages = []
    home, result = install.provision(rehearsal, True, stages.append)
    assert stages == list(wizard.STAGES)[3:]
    assert result == json.loads((home / "Bundle/verified.json").read_text()) == report
    assert not list((home / "Station").iterdir()) and not (tmp_path / "unused").exists()
    assert calls[0][-1] == install.SIGNATURE
    assert [call[1] for call in calls[1:4]] == ["sync", "pip", "pip"]
    assert all("--offline" in cmd and "--no-config" in cmd for cmd in calls[1:4])
    assert {"--locked", "--no-install-project", "--no-dev", "--no-build", "copy"} <= set(calls[1])
    assert "--no-deps" in calls[2] and calls[2][-1] == build.WHEEL
    assert calls[3][2] == "check"
    assert calls[4][1:] == ("-I", "-B", "station.py", "--finish")
    assert calls[5][1:] == ("-I", "-B", "station.py", "--verify")


@pytest.mark.parametrize("fail_at", [1, 2, 3, 4, 5])
def test_interrupted_rehearsal_leaves_no_receipt(tmp_path, monkeypatch, rehearsal, fail_at):
    calls = []

    def fail(cmd, **kwargs):
        calls.append(cmd)
        if len(calls) == fail_at:
            raise subprocess.CalledProcessError(1, cmd)
        return SimpleNamespace(stdout=b"")

    monkeypatch.setattr(subprocess, "run", fail)
    with pytest.raises(subprocess.CalledProcessError):
        install.provision(rehearsal, True, lambda _: None)
    assert len(calls) == fail_at
    (home,) = (tmp_path / ".tmp").glob("fv6c-*/FactoryVisionAI")
    assert not (home / "Bundle/verified.json").exists()
    assert not list((home / "Station").iterdir())


CLI = ["--wheel", build.WHEEL, "--sha256", "d" * 64]


@pytest.mark.parametrize(
    "language,expected", [("el", "Δεν έγινε εγκατάσταση"), ("en", "No installation")]
)
def test_default_checks_only(monkeypatch, capsys, language, expected):
    monkeypatch.setattr(install, "prepare", lambda *args: ())
    monkeypatch.setattr(install, "provision", lambda *args: pytest.fail("unexpected installation"))
    assert wizard.main([*CLI, "--language", language]) == 0
    assert expected in capsys.readouterr().out


@pytest.mark.parametrize("tty,reply", [(False, "INSTALL"), (True, ""), (True, "yes")])
def test_first_install_requires_interactive_consent(tmp_path, monkeypatch, tty, reply):
    monkeypatch.setattr(install, "prepare", lambda *args: ())
    monkeypatch.setattr(install, "provision", lambda *args: pytest.fail("unexpected installation"))
    monkeypatch.setattr(wizard.sys, "stdin", SimpleNamespace(isatty=lambda: tty))
    monkeypatch.setattr("builtins.input", lambda _: reply)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    assert wizard.main([*CLI, "--install"]) == 2
    assert not list(tmp_path.iterdir())


def test_error_only_shows_stage(monkeypatch, capsys):
    def fail(kit, wheel, digest, stage):
        stage("tools")
        raise ValueError("private diagnostic")

    monkeypatch.setattr(install, "prepare", fail)
    assert wizard.main(CLI) == 1
    output = capsys.readouterr().out
    assert "[tools]" in output and "private diagnostic" not in output
