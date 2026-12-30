"""Local CI handoff and opt-in focused pytest reporting. Never store logs or test IDs."""

import hashlib
import json
import os
import re
import subprocess
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from xml.etree import ElementTree

import pytest


def revision(root):
    """Report the base and presence of edits without recording names or diff content."""
    if (root / ".git").exists():

        def git(*args):
            return subprocess.check_output(
                ["git", "--no-optional-locks", *args],
                cwd=root,
                stderr=subprocess.DEVNULL,
                timeout=15,
            ).strip()

        try:
            head = git("rev-parse", "HEAD")
            dirty = bool(git("status", "--porcelain", "--untracked-files=normal"))
            if re.fullmatch(rb"[0-9a-f]{40,64}", head):
                return head.decode("ascii") + (" with local edits" if dirty else " clean")
        except (OSError, subprocess.SubprocessError):
            pass
    return "unavailable"


class Checkpoint:
    def __init__(self, root, *, focused=False):
        self.scope = "Focused pytest" if focused else "Full offline CI"
        prefix = "focused" if focused else "ci"
        self.folder = root / ".tmp" / f"{prefix}-{uuid.uuid4().hex}"
        self.folder.mkdir(parents=True)
        self.file = self.folder / "milestone.md"
        self.started = datetime.now(UTC)
        tag = os.environ.get("FV_MILESTONE", "")
        self.tag = tag if re.fullmatch(r"[A-Z0-9][A-Z0-9.-]{0,23}", tag) else "unlabelled"
        self.completed = []
        self.details = [f"- Source at start · {revision(root)}"]
        self.current = "Preflight"
        print(f"Local milestone report in .tmp/{self.folder.name}/milestone.md", flush=True)
        self.save("INCOMPLETE")

    def save(self, status):
        now = datetime.now(UTC)
        lines = [
            f"# FactoryVision AI · {self.tag}",
            "",
            f"**{self.scope} · {status}**",
            "",
            f"Started {self.started.isoformat(timespec='seconds')}",
            f"Updated {now.isoformat(timespec='seconds')}",
            "",
            *(f"- Completed {stage}" for stage in self.completed),
        ]
        if self.current:
            lines.append(f"- Last stage entered · {self.current}")
        lines.extend(self.details)
        lines.extend(
            [
                "",
                "This record covers only the checks listed for this run.",
                "Physical trials, scientific validation and publication remain separate.",
            ]
        )
        temporary = self.file.with_suffix(".partial")
        temporary.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
        # Windows scanners can briefly hold either name without delete sharing.
        for delay in (0.02, 0.05, 0.1, 0.25, 0.5):
            try:
                temporary.replace(self.file)
                return
            except PermissionError:
                time.sleep(delay)
        temporary.replace(self.file)

    def advance(self, stage):
        self.completed.append(self.current)
        self.current = stage
        self.save("INCOMPLETE")

    def finish(self, success):
        if success:
            self.completed.append(self.current)
            self.current = None
        self.save("PASS" if success else "FAILED")

    def tests(self):
        suite = ElementTree.parse(self.folder / "tests.xml").getroot().find("testsuite")
        if suite is None:
            raise ValueError("Missing test summary.")
        count, skipped, failed, errors = (
            int(suite.attrib[key]) for key in ("tests", "skipped", "failures", "errors")
        )
        if count <= 0 or not 0 <= skipped < count or failed or errors:
            raise ValueError("Invalid successful test evidence.")
        self.details.append(f"- Tests · {count - skipped} passed, {skipped} skipped")

    def distribution(self, archive):
        label = "Wheel" if archive.suffix == ".whl" else "Source archive"
        with archive.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        self.details.append(f"- {label} SHA-256 `{digest}`")
        return digest

    def sbom(self):
        raw = (self.folder / "app.cdx.json").read_bytes()
        count = len(json.loads(raw)["components"])
        self.details.append(
            f"- [App SBOM](app.cdx.json) · {count} dependencies · "
            f"SHA-256 `{hashlib.sha256(raw).hexdigest()}`"
        )


def pytest_sessionstart(session):
    """Only loaded for explicitly selected focused tests with -p scripts.milestone."""
    report = Checkpoint(Path(__file__).resolve().parents[1], focused=True)
    session.fv_checkpoint = report
    report.advance("Selected tests")


@pytest.hookimpl(wrapper=True, tryfirst=True)
def pytest_sessionfinish(session):
    result = yield
    finish_focused(session)
    return result


def finish_focused(session):
    report = session.fv_checkpoint
    reporter = session.config.pluginmanager.getplugin("terminalreporter")
    if reporter is not None:
        counts = [
            f"{len(reporter.stats.get(key, []))} {key}"
            for key in ("passed", "skipped", "failed", "error", "xfailed", "xpassed")
        ]
        report.details.append("- Tests · " + ", ".join(counts))
    if session.exitstatus:
        report.finish(False)
    elif session.config.option.collectonly or reporter is None or not reporter.stats.get("passed"):
        report.save("INCOMPLETE")
    else:
        report.finish(True)
