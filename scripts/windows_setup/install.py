"""Offline first installation from the reviewed FactoryVision checkout, for Windows x64."""

import ctypes
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
import zipfile
from pathlib import Path

from factoryvision import station_check

from . import build

PYTHON_ARCHIVE = "cc28026a650970cc1570bb127312f1f9634eb67abfe157ae6ca1acbbc627d091"
UV_EXE = "f45d1cb9d9140ca6d3f4005fdfc0ebeccf849fd04d1dc85804155cb923f1597b"
PROJECT = "42ef7067c0874537a592f1b4b8ff8b52e5433e5314ce49f6ceac1bdf3c020b76"
LOCK = "8f391a8448e3fe87149f88dd296171d1a2cd3d3aa1d65d9978f335a60a1d8717"
NAME = "FactoryVisionAI"
SIGNATURE = (
    "$s = Get-AuthenticodeSignature -LiteralPath $env:FV_SETUP_INTERPRETER; "
    "if ($s.Status -ne 'Valid' -or $s.SignerCertificate.Subject "
    "-notmatch 'O=Python Software Foundation') {exit 1}"
)


def require(ok):
    if not ok:
        raise ValueError("Setup requirement not met.")


def local(folder):
    station_check.check_local_root(folder)
    require(ctypes.windll.kernel32.GetDriveTypeW(folder.anchor) == 3)
    return folder


def checked_bytes(path, expected):
    local(path.parent)
    data = station_check.read_member(path.parent, path.name, 64 * 1024**2)
    require(hashlib.sha256(data).hexdigest() == expected)
    return data


def configuration(data, pin):
    # Only the two text configuration files may have Git's Windows checkout line endings.
    normalized = data.replace(b"\r\n", b"\n")
    require(hashlib.sha256(normalized).hexdigest() == pin)
    return normalized


def prepare(kit, wheel, digest, stage):
    stage("profile")
    require(sysconfig.get_platform() == "win-amd64" and sys.version_info[:3] == (3, 14, 10))
    require(sys.implementation.name == "cpython" and not ctypes.windll.shell32.IsUserAnAdmin())
    require(Path(sys.prefix) == build.ROOT / ".venv-31410")
    local(build.ROOT)
    tools = local(kit / ".tools")
    cache = local(kit / ".uv-cache")
    require(Path(sys.base_prefix) == tools / "python-3.14.10")

    stage("tools")
    archive = checked_bytes(tools / "python-3.14.10-amd64.zip", PYTHON_ARCHIVE)
    uv = tools / "uv-0.13.5" / "uv.exe"
    checked_bytes(uv, UV_EXE)
    with zipfile.ZipFile(io.BytesIO(archive)) as package:
        # The bootstrap interpreter must come from this same reviewed kit.
        require(
            package.read("python.exe")
            == station_check.read_member(local(Path(sys.base_prefix)), "python.exe", 1024**2)
        )

    stage("wheel")
    data, baseline = build.checked_wheel(wheel, digest)
    resources = {
        key: station_check.read_member(local(path.parent), path.name, 8 * 1024**2)
        for key, path in build.RESOURCES.items()
    }
    for name, pin in (("pyproject.toml", PROJECT), ("uv.lock", LOCK)):
        resources[name] = configuration(resources[name], pin)
    resources[build.WHEEL] = data
    resources["build.txt"] = f"{digest}\n{baseline}\n".encode("ascii")
    return archive, resources, uv, cache


def environment(home, cache):
    env = {
        k: v
        for k, v in os.environ.items()
        if not k.upper().startswith(("UV_", "PYTHON", "PIP_", "CONDA_", "VIRTUAL_ENV"))
    }
    return {
        **env,
        "UV_OFFLINE": "1",
        "UV_PYTHON_DOWNLOADS": "never",
        "UV_NO_PROGRESS": "1",
        "UV_CACHE_DIR": str(cache),
        "UV_PROJECT_ENVIRONMENT": str(home / "App"),
        "FV_SETUP_INTERPRETER": str(home / "Runtime/python.exe"),
    }


def destination(rehearse):
    # Rehearsals can only write a new child in the project's ignored test area.
    if rehearse:
        parent = build.ROOT / ".tmp"
        parent.mkdir(exist_ok=True)
        return local(parent)
    return local(Path(os.environ["LOCALAPPDATA"]))


def provision(inputs, rehearse, stage):
    archive, resources, uv, cache = inputs
    stage("destination")
    parent = destination(rehearse)
    require(shutil.disk_usage(parent).free >= 5 * 1024**3)
    if rehearse:
        parent = local(Path(tempfile.mkdtemp(prefix="fv6c-", dir=parent)))
    home = parent / NAME
    home.mkdir()  # Exclusive claim. Never reuse even an empty or interrupted installation.
    local(home)
    bundle = home / "Bundle"
    bundle.mkdir()
    for name, content in resources.items():
        with (bundle / name).open("xb") as stream:
            stream.write(content)
    stage("runtime")
    # Only the pinned upstream ZIP is extracted. No self-extracting installer is used.
    with zipfile.ZipFile(io.BytesIO(archive)) as package:
        package.extractall(home / "Runtime")
    (home / "Station").mkdir()
    env = environment(home, cache)

    def run(*cmd):
        return subprocess.run(
            cmd,
            cwd=bundle,
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=600,
            check=True,
        ).stdout

    stage("signature")
    shell = Path(os.environ["SYSTEMROOT"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    # Resolve Get-AuthenticodeSignature from Windows PowerShell, even under a pwsh parent.
    env["PSMODULEPATH"] = str(shell.parent / "Modules")
    run(shell, "-NoProfile", "-NonInteractive", "-Command", SIGNATURE)
    stage("cache")
    run(
        uv,
        "sync",
        "--offline",
        "--no-config",
        "--locked",
        "--extra",
        "app",
        "--no-dev",
        "--no-install-project",
        "--no-build",
        "--link-mode",
        "copy",
        "--python",
        home / "Runtime/python.exe",
    )
    stage("package")
    app = home / "App/Scripts/python.exe"
    run(
        uv,
        "pip",
        "install",
        "--no-config",
        "--offline",
        "--no-deps",
        "--no-build",
        "--link-mode",
        "copy",
        "--python",
        app,
        build.WHEEL,
    )
    run(uv, "pip", "check", "--no-config", "--offline", "--python", app)
    stage("verify")
    verified = json.loads(run(app, "-I", "-B", "station.py", "--finish"))
    expected, baseline = resources["build.txt"].decode("ascii").splitlines()
    require(verified["wheel_sha256"] == expected and verified["station_baseline"] == baseline)
    require(verified["cpu_nms"] == "PASS" and verified["deployment_allowed"] is False)
    require(not any((home / "Station").iterdir()))
    # Publish the receipt only after the subprocess exits successfully.
    with (bundle / "verified.json").open("x", encoding="ascii") as output:
        json.dump(verified, output, indent=2)
    require(json.loads(run(app, "-I", "-B", "station.py", "--verify")) == verified)
    return home, verified
