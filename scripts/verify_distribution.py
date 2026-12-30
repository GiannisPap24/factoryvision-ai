"""Inspect distribution members and text without extracting or publishing them."""

import argparse
import hashlib
import json
import posixpath
import re
import tarfile
import zipfile
from pathlib import Path
from urllib.parse import unquote, urlsplit

PRIVATE_PATH = re.compile(r"(?:[A-Z]:[/\\]+Users[/\\]+|/(?:home|Users)/)[^\s/\\]+", re.I)
SECRET = re.compile(
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|"
    r"\b(?:ghp_|github_pat_)[A-Za-z0-9_]{20,}|\bAKIA[A-Z0-9]{16}\b"
)
FORBIDDEN_ROOTS = {
    ".factoryvision",
    ".factoryvision-recovery",
    ".git",
    "data",
    "runs",
    "reports",
    ".tmp",
    ".tools",
    ".uv-cache",
}
FORBIDDEN_SUFFIXES = {
    ".pt",
    ".pth",
    ".png",
    ".jpg",
    ".jpeg",
    ".zip",
    ".exe",
    ".dll",
    ".fvac",
    ".fvbk",
    ".fvi5",
}
# The generated header icon is the sole allowed image. Pin both its path and bytes.
BRAND_PATH = "factoryvision/app/brand.webp"
BRAND_SHA256 = "bf5c58e2eb41c50ba9b869796ebd2bc0a2d7c75fe759c4def2a74c20065a756f"
FONT_ROOT = "factoryvision/app/fonts/"
# Trusted repository pins, never a manifest supplied by the inspected archive.
FONT_MANIFEST = json.loads(
    (Path(__file__).parents[1] / "src" / FONT_ROOT / "manifest.json").read_text(encoding="utf-8")
)


def inspect_distribution(archive: Path) -> dict:
    """Return sanitized findings; never print matched private content."""
    if archive.suffix == ".whl":
        with zipfile.ZipFile(archive) as package:
            contents = {n: package.read(n) for n in package.namelist() if not n.endswith("/")}
    else:
        with tarfile.open(archive) as package:
            contents = {
                member.name.split("/", 1)[-1]: package.extractfile(member).read()
                for member in package.getmembers()
                if member.isfile()
            }
    findings = []
    for name, payload in contents.items():
        path = Path(name)
        first = name.split("/", 1)[0]
        if (
            first in FORBIDDEN_ROOTS
            or first.startswith(".venv")
            or path.name in {"AGENTS.md", ".env"}
            or path.suffix.lower() in FORBIDDEN_SUFFIXES
            or path.name.lower().endswith(".fvi5.partial")
            or ".sqlite3" in path.name.lower()
            or ".." in path.parts
            or name.startswith(("/", "\\"))
        ):
            findings.append({"member": name, "rule": "forbidden-member"})
        prefix = "src/" if archive.suffix != ".whl" else ""
        if name == prefix + BRAND_PATH:
            if hashlib.sha256(payload).hexdigest() != BRAND_SHA256:
                findings.append({"member": name, "rule": "brand-integrity"})
            continue
        font_prefix = prefix + FONT_ROOT
        approved_fonts = {
            font_prefix + file: digest for file, digest in FONT_MANIFEST["files"].items()
        }
        if name in approved_fonts:
            if hashlib.sha256(payload).hexdigest() == approved_fonts[name]:
                license_payload = contents.get(font_prefix + "LICENSE.txt", b"")
                if hashlib.sha256(license_payload).hexdigest() != FONT_MANIFEST["licenseSha256"]:
                    findings.append({"member": name, "rule": "missing-or-altered-font-license"})
                continue
            findings.append({"member": name, "rule": "font-integrity"})
        try:
            text = payload.decode("utf-8")
        except UnicodeDecodeError:
            findings.append({"member": name, "rule": "unexpected-binary"})
            continue
        normalized = text.replace("\\\\", "\\")
        for rule, pattern in [("private-path", PRIVATE_PATH), ("secret-pattern", SECRET)]:
            for number, line in enumerate(normalized.splitlines(), 1):
                if pattern.search(line):
                    findings.append({"member": name, "line": number, "rule": rule})
        if path.suffix == ".md":
            for url in re.findall(r"\]\(([^\s)]+)(?:\s+\"[^\"]*\")?\)", text):
                parsed = urlsplit(url.strip("<>"))
                if parsed.scheme or parsed.netloc or not parsed.path:
                    continue
                target = posixpath.normpath(
                    posixpath.join(posixpath.dirname(name), unquote(parsed.path))
                )
                if target not in contents:
                    findings.append({"member": name, "rule": "missing-doc-link", "target": target})
    return {"archive": archive.name, "members": len(contents), "findings": findings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archives", nargs="+", type=Path)
    args = parser.parse_args()
    results = [inspect_distribution(path) for path in args.archives]
    print(json.dumps(results, indent=2))
    raise SystemExit(1 if any(r["findings"] for r in results) else 0)


if __name__ == "__main__":
    main()
