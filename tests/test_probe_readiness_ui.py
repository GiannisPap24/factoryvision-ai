"""Diagnostic recovery has no path to model or inspection data."""

import os
import secrets

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_accounts_ui import _sign_in
from test_probe_accounts_ui import shared as shared
from test_probe_client import offline_api as offline_api
from test_probe_verify_ui import _record, _text
from test_probe_verify_ui import site as site
from test_review_app import button

from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_backup as backup
from factoryvision.inference import probe_readiness as health


def test_recovery_admin_only_no_background_verification(shared, site, offline_api):
    at, root, _, password = shared
    audit.prepare(site[-1], root)
    _sign_in(at, "owner", password)
    assert "No independent check" not in _text(at)
    at.toggle("fv_probe_readiness").set_value(True).run()
    assert not at.exception and "No independent check recorded" in _text(at)
    assert "No diagnostic requests" in _text(at)
    button(at, "Sign out").click().run()
    assert "fv_probe_readiness" not in at.session_state
    for alias in ("operator", "supervisor"):
        _sign_in(at, alias, password)
        assert not any(t.label == "Recovery readiness" for t in at.toggle)
        button(at, "Sign out").click().run()
    assert not offline_api


@pytest.mark.skipif(os.name != "nt", reason="Windows diagnostics recovery")
def test_status_is_historical_even_after_file_removed(shared, site, tmp_path_factory, offline_api):
    at, root, admin, password = shared
    _record(site)
    path = tmp_path_factory.mktemp("vault") / "copy.fvbk"
    reference = tmp_path_factory.mktemp("retained")
    (reference / audit.FILENAME).write_bytes((site[-1] / audit.FILENAME).read_bytes())
    key = secrets.token_bytes(32)
    result = backup.create(root, admin, path, key)
    health.check(root, admin, path, key, result.fingerprint, reference=reference)
    path.unlink()
    _sign_in(at, "owner", password)
    at.toggle("fv_probe_readiness").set_value(True).run()
    assert not at.exception
    words = _text(at)
    assert "match the recorded check" in words and "cannot verify present custody" in words
    assert "No recorded pass" in " ".join(m.value for m in at.markdown)
    assert all(v not in words for v in (str(root), str(path), result.fingerprint, key.hex()))
    (root / health._FILE).write_bytes(b"corrupt")
    button(at, "Refresh recovery status").click().run()
    assert "Status unavailable" in _text(at) and "match the recorded check" not in _text(at)
    assert not at.exception and not offline_api
