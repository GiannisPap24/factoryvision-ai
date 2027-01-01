"""Match an approved wheel to the current source checkout before installation."""

import io
import tempfile
import zipfile
from pathlib import Path

from scripts.verify_distribution import inspect_distribution

from factoryvision import release_pair, station_check

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
WHEEL = "factoryvision_ai-0.1.0-py3-none-any.whl"
RESOURCES = {
    "pyproject.toml": ROOT / "pyproject.toml",
    "uv.lock": ROOT / "uv.lock",
    "station.py": HERE / "station.py",
    "LICENSE": ROOT / "LICENSE",
    "Guide.md": ROOT / "docs/protocols/windows-setup.md",
}


def require(condition):
    if not condition:
        raise ValueError("Check the Windows build environment and the approved release inputs.")


def checked_wheel(wheel, expected):
    require(wheel.name == WHEEL)
    station_check.check_local_root(wheel.absolute().parent)
    data = station_check.read_member(wheel.parent, WHEEL, 16 * 1024**2)
    release = release_pair.inspect(data, expected)
    # The scanner and ZIP reader must see the exact bytes that passed the receipt check.
    with tempfile.TemporaryDirectory(dir=station_check.trial_root()) as temp:
        snapshot = Path(temp) / WHEEL
        snapshot.write_bytes(data)
        require(not inspect_distribution(snapshot)["findings"])
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # Match the entire installed package to this reviewed source checkout.
        names = {name for name in archive.namelist() if name.startswith("factoryvision/")}
        files = {
            p.relative_to(ROOT / "src").as_posix(): p
            for p in (ROOT / "src/factoryvision").rglob("*")
            if p.is_file() and "__pycache__" not in p.parts
        }
        require(names == files.keys())
        require(all(archive.read(k) == v.read_bytes() for k, v in files.items()))
    return data, release.baseline
