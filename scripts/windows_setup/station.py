"""Installed setup companion. Keep all inspection data in the separate Station directory."""

import json
import os
import re
import socket
import sys
from pathlib import Path

BUNDLE = Path(__file__).absolute().parent
HOME = BUNDLE.parent
URL = "http://127.0.0.1:8501"


def check(ok):
    if not ok:
        raise ValueError("Station verification failed.")


def verify():
    from factoryvision import release_pair, runtime_notices, station_check

    station_check.check_local_root(BUNDLE)
    station_check.check_local_root(HOME / "Station")
    station_check.check_local_root(HOME / "App")
    station_check.check_local_root(HOME / "Runtime")
    check(sys.flags.isolated and Path(sys.prefix) == HOME / "App")
    check(Path(sys.base_prefix) == HOME / "Runtime")
    receipt = station_check.read_member(BUNDLE, "build.txt", 160).decode("ascii")
    wheel_digest, baseline = receipt.splitlines()
    check(all(re.fullmatch("[0-9a-f]{64}", item) for item in (wheel_digest, baseline)))
    data = station_check.read_member(
        BUNDLE, "factoryvision_ai-0.1.0-py3-none-any.whl", 16 * 1024**2
    )
    check(release_pair.inspect(data, wheel_digest).baseline == baseline)
    profile = station_check.report(baseline)
    check(
        profile["installation_status"] == "BASELINE_MATCHES" and profile["baseline_id"] == baseline
    )
    check(profile["verified_entries"] > 0 and not profile["deployment_allowed"])
    notices = runtime_notices.report()
    check(notices["status"] == "INVENTORY_MATCH")
    check(len(notices["components"]) == 49 and notices["matching_notices"] == 166)
    check(notices["without_notice"] == 1 and not notices["deployment_allowed"])
    return {
        "schema": "factoryvision-setup-check-v1",
        "station_baseline": baseline,
        "wheel_sha256": wheel_digest,
        "verified_entries": profile["verified_entries"],
        "installation_status": profile["installation_status"],
        "notices": notices["status"],
        "notice_gaps": notices["without_notice"],
        "deployment_allowed": False,
    }


def approved_install():
    from factoryvision import station_check

    current = verify()
    verified = json.loads(station_check.read_member(BUNDLE, "verified.json", 2048))
    check(verified == {**current, "cpu_nms": "PASS"})
    return verified


def finish_install():
    report = verify()
    import torch
    import torchvision

    from factoryvision.app import ui

    check(callable(ui.render))
    check(torch.version.cuda is None and torch.version.hip is None)
    boxes = torch.tensor([[0.0, 0.0, 1.0, 1.0], [0.0, 0.0, 1.0, 1.0], [2.0, 2.0, 3.0, 3.0]])
    check(torchvision.ops.nms(boxes, torch.tensor([0.9, 0.8, 0.7]), 0.5).tolist() == [0, 2])
    report["cpu_nms"] = "PASS"
    return report


def start():
    approved_install()
    os.chdir(HOME / "Station")
    from factoryvision.app.__main__ import main

    with socket.socket() as probe:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        probe.bind(("127.0.0.1", 8501))
    print("FactoryVision AI   " + URL + "   |   Ctrl+C to stop", flush=True)
    main()


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--finish"]:
            print(json.dumps(finish_install(), sort_keys=True))
        elif sys.argv[1:] == ["--verify"]:
            print(json.dumps(approved_install(), sort_keys=True))
        elif not sys.argv[1:]:
            start()
        else:
            raise ValueError("Invalid option.")
    except Exception:
        print("FactoryVision AI could not start or verify this build. See Bundle/Guide.md.")
        if sys.argv[1:] == [] and sys.stdin.isatty():
            input("Press Enter to close.")
        raise SystemExit(1) from None
