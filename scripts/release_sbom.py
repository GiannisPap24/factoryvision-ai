"""Produce a local, minimal CycloneDX 1.5 inventory for the locked app extra."""

import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from urllib.parse import quote


def require(condition):
    if not condition:
        raise ValueError("Unexpected app dependency inventory.")


def inventory(raw, project, notices):
    """Keep approved identities and the complete dependency graph. Drop all other data."""
    require(raw["bomFormat"] == "CycloneDX" and raw["specVersion"] == "1.5")
    require(isinstance(notices, dict) and notices and project["name"] == "factoryvision-ai")
    expected = {name: info["version"] for name, info in notices.items()}
    require(project["name"] not in expected)
    expected[project["name"]] = project["version"]
    refs = {}
    seen = set()

    def component(item):
        name, version, ref = item["name"], item["version"], item["bom-ref"]
        require(
            item["type"] == "library"
            and name not in seen
            and name in expected
            and expected[name] == version
            and re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name)
            and re.fullmatch(r"[0-9][A-Za-z0-9.+!-]*", version)
            and isinstance(ref, str)
            and ref
            and ref not in refs
        )
        seen.add(name)
        refs[ref] = f"{name}@{version}"
        return {"type": "library", "name": name, "version": version, "bom-ref": refs[ref]}

    root = component(raw["metadata"]["component"])
    require(root["name"] == project["name"])
    components = []
    for item in raw["components"]:
        library = component(item)
        library["purl"] = f"pkg:pypi/{library['name']}@{quote(library['version'])}"
        components.append(library)
    require(seen == expected.keys())

    edges = {}
    for entry in raw["dependencies"]:
        parent = refs[entry["ref"]]
        children = entry.get("dependsOn", [])
        require(parent not in edges and isinstance(children, list))
        targets = [refs[child] for child in children]
        require(parent not in targets and len(targets) == len(set(targets)))
        edges[parent] = sorted(targets)
    pending = {root["bom-ref"]}
    reached = set()
    while pending:
        parent = pending.pop()
        reached.add(parent)
        pending.update(set(edges[parent]) - reached)
    require(len(reached) == len(refs))
    return {
        "bomFormat": "CycloneDX",
        "specVersion": "1.5",
        "version": 1,
        "metadata": {"component": root},
        "components": sorted(components, key=lambda x: x["name"]),
        "dependencies": [{"ref": key, "dependsOn": edges[key]} for key in sorted(edges)],
    }


def export(uv, destination):
    root = Path(__file__).resolve().parents[1]
    result = subprocess.run(
        [
            uv,
            "export",
            "--offline",
            "--locked",
            "--no-dev",
            "--extra",
            "app",
            "--format",
            "cyclonedx1.5",
            "--python",
            sys.executable,
        ],
        cwd=root,
        stdout=subprocess.PIPE,
        check=True,
        timeout=120,
    )
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    notices = root / "src/factoryvision/runtime_notices.json"
    document = inventory(
        json.loads(result.stdout), project, json.loads(notices.read_text(encoding="utf-8"))
    )
    with destination.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write(json.dumps(document, indent=2) + "\n")
    print(f"PASS: {len(document['components'])} locked app dependencies match runtime notices.")


if __name__ == "__main__":
    try:
        export(sys.argv[1], Path(sys.argv[2]))
    except (ValueError, KeyError, TypeError, OSError, subprocess.SubprocessError):
        raise SystemExit("FAIL: unable to verify offline CycloneDX inventory.") from None
