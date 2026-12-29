"""Opt-in Windows test of a disposable synthetic listener with two local processes."""

import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from factoryvision import probe_api as api
from factoryvision.inference import probe_service, probe_store
from factoryvision.inference.capture_probe import pattern_png

_BASE = "/v1/probes"
_LIST = ("GET", _BASE, None)
_STATUS = ("GET", _BASE + "/1", None)
_CANCEL = ("POST", _BASE + "/1/cancel", None)


def _submit(frames):
    if frames:
        return "POST", _BASE + "/1/frames/dim", pattern_png("dim")
    return "POST", _BASE, b'{"slot":1,"condition":"dim"}'


def _other_process():
    # Test-only grants arrive through a private stdin pipe. Never echo the input.
    frames, *grants = json.loads(sys.stdin.buffer.read(512))
    endpoint = api.Endpoint(*grants)
    for method, route, body in (_LIST, _STATUS, _submit(frames), _CANCEL):
        code, result = api._call(endpoint, method, route, body)
        if code != 403 or result != {
            "source": "synthetic",
            "inference_executed": False,
            "error": "forbidden",
        }:
            raise RuntimeError


def _check_scope(frames):
    with TemporaryDirectory(prefix="fv-caller-") as directory:
        path = Path(directory) / "probe.sqlite3"
        identity = probe_store.initialize(path)
        scope = probe_service.Scope(1, ("dim",), frames=frames)
        with api.serve(path, identity, scope=scope) as endpoint:
            if api._call(endpoint, *_LIST)[1].get("records") != []:
                raise RuntimeError
            grants = [endpoint.port, endpoint.token, endpoint.submit_token, endpoint.cancel_token]
            subprocess.run(
                [sys.executable, "-I", "-B", __file__, "--other-process"],
                input=json.dumps([frames, *grants]).encode("ascii"),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=15,
                check=True,
            )
            if api._call(endpoint, *_LIST)[1].get("records") != []:
                raise RuntimeError
            if api._call(endpoint, *_submit(frames))[0] != 202:
                raise RuntimeError
            if api._call(endpoint, *_STATUS)[1].get("slot") != 1:
                raise RuntimeError
            code, record = api._call(endpoint, *_CANCEL)
            if code not in (200, 202) or record.get("slot") != 1:
                raise RuntimeError
    return 4


def check():
    denials = sum(_check_scope(frames) for frames in (False, True))
    return {"source": "synthetic", "other_process_denials": denials, "owner_verified": True}


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--other-process"]:
            _other_process()
        elif not sys.argv[1:]:
            print(json.dumps(check()))
        else:
            raise RuntimeError
    except Exception:
        raise SystemExit("Synthetic caller check failed.") from None
