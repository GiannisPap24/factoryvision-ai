"""Restoration status is visible only after a successful diagnostics sign-in."""

import os
import secrets

import pytest
from streamlit.testing.v1 import AppTest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_probe_accounts_ui import _sign_in
from test_probe_activity import run
from test_probe_activity import station as station
from test_probe_activity_ui import _show, _words
from test_probe_backup import ready as ready
from test_probe_backup import reserve, rotate
from test_probe_client import offline_api as offline_api
from test_review_app import button

from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_backup as backup

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows CNG and DPAPI")


def test_post_recovery_banner_and_timeline(ready, monkeypatch, tmp_path, local_event_loop_ipc):
    root, admin, op, _, path, key = ready
    run(root, op)
    rotate(root, admin)
    s = backup.create(root, admin, path, key)
    new = reserve(tmp_path, monkeypatch)
    pw = secrets.token_urlsafe(27)
    backup.restore(new, path, key, s.fingerprint, pw, retired=True)
    at = AppTest.from_string(
        "from factoryvision.app import probe_ui\nfrom pathlib import Path\n"
        "probe_ui.entry(Path(" + repr(str(new)) + "))",
        default_timeout=12,
    )
    at.run()
    assert "Restored station" not in _words(at)
    _sign_in(at, "shift-owner", pw)
    text = _words(at)
    assert "Restored station" in text and "1 request imported" in text and "Recovery time" in text
    assert s.fingerprint[:12] in text and s.fingerprint not in text
    assert all(v not in text for v in (str(root), str(new), key.hex(), pw, "Run requested"))
    button(at, "Sign out").click().run()
    assert "Restored station" not in _words(at)
    owner = ac.login(new, "shift-owner", pw)
    review = secrets.token_urlsafe(27)
    ac.provision(new, owner, "shift-review", "supervisor", review, replace=True)
    _sign_in(at, "shift-review", review)
    _show(at)
    text = _words(at)
    assert "Archive 1" in text and "shift-one · Operator" in text and "Restored station" in text
    assert not at.get("download_button")
