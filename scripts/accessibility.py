"""Launch a separate loopback-only Streamlit session for synthetic accessibility checks."""

import argparse
import base64
import hashlib
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
AXE = ROOT / ".tools/axe-core-4.14.1/node_modules/axe-core/axe.min.js"
DIGEST = "29348999450cdf2849a8e70b7912fc2da85a849da39c0d0d5394f51d4a9ed95c"


def engine():
    raw = AXE.read_bytes()
    if hashlib.sha256(raw).hexdigest() != DIGEST:
        raise ValueError("Unexpected axe-core build.")
    return base64.b64encode(raw).decode("ascii")


def launch(port):
    if not 1024 <= port <= 65535:
        raise ValueError("Invalid local port.")
    engine()
    base = ROOT / ".tmp"
    base.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="axe-", dir=base) as directory:
        print("Developer preview. Use generated inputs only. Leave Camera off.", flush=True)
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-m",
                "streamlit",
                "run",
                str(Path(__file__).resolve()),
                f"--theme.base={ROOT / 'src/factoryvision/app/theme.toml'}",
                "--server.address=127.0.0.1",
                f"--server.port={port}",
                "--server.headless=true",
                "--browser.gatherUsageStats=false",
                "--server.fileWatcherType=none",
                "--server.runOnSave=false",
                "--server.maxUploadSize=8",
                "--server.enableStaticServing=false",
                "--server.enableCORS=true",
                "--server.enableXsrfProtection=true",
                "--client.showErrorDetails=false",
                "--client.toolbarMode=minimal",
            ],
            cwd=directory,
            env={**os.environ, "FV_AXE_SESSION": Path(directory).name},
            check=True,
        )


def render():
    import streamlit as st

    from factoryvision.app import ui

    cwd = Path.cwd()
    if (
        cwd.parent != ROOT / ".tmp"
        or not cwd.name.startswith("axe-")
        or cwd.name != os.environ.get("FV_AXE_SESSION")
        or st.get_option("server.address") != "127.0.0.1"
    ):
        raise RuntimeError("Start this preview with scripts/accessibility.py.")
    if Path(ui.__file__).resolve() != ROOT / "src/factoryvision/app/ui.py":
        raise RuntimeError("The preview requires this checkout's editable app.")
    source = engine()
    ui.render(ui.service())
    with st.container(key="fv-axe-review", border=True):
        # A fresh identifier makes Streamlit run a fresh check after each full rerender.
        panel = Path(__file__).with_name("accessibility.html").read_text(encoding="utf-8")
        st.html(
            panel.replace("SCAN_ID", uuid.uuid4().hex).replace("AXE_ENGINE", source),
            unsafe_allow_javascript=True,
        )


if __name__ == "__main__":
    from streamlit.runtime import exists

    if exists():
        render()
    else:
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--port", type=int, default=8564)
        launch(parser.parse_args().port)
