"""Visual controls expose maintenance counts to admins and verified history to supervisors."""

import os

import pytest
from test_app import local_event_loop_ipc as local_event_loop_ipc
from test_launch_readiness import source_app as source_app
from test_probe_accounts_ui import _sign_in
from test_probe_accounts_ui import shared as shared
from test_probe_activity import run
from test_probe_activity_ui import _show, _words
from test_probe_client import offline_api as offline_api
from test_probe_verify_ui import site as site
from test_review_app import button

from factoryvision.app import probe_login
from factoryvision.inference import probe_accounts as ac
from factoryvision.inference import probe_archive as archive
from factoryvision.inference import probe_audit as audit
from factoryvision.inference import probe_client as client

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows profile protection")


@pytest.fixture
def ready(shared, monkeypatch, tmp_path_factory):
    at, root, _, password = shared
    folder = tmp_path_factory.mktemp("retained")
    monkeypatch.delenv(audit.ENVIRONMENT)
    monkeypatch.setenv(archive.ENVIRONMENT, str(folder))
    op = ac.login(root, "operator", password)
    rev = ac.login(root, "supervisor", password)
    assert not run(root, op).blocked
    client.review_local(root, rev)
    return at, root, rev, password, folder


def labels(at):
    assert not at.exception
    return {b.label for b in at.button}


def test_only_admin_can_move_but_not_review_entries(ready):
    at, root, _, password, folder = ready
    _sign_in(at, "operator", password)
    assert "Preview archive" not in labels(at)
    button(at, "Sign out").click().run()
    _sign_in(at, "owner", password)
    assert "Confirm archive" not in labels(at)
    button(at, "Preview archive").click().run()
    text = _words(at)
    assert "5 stored records" in text and "1 review slot" in text and "Early archive" in text
    assert "Run requested" not in text and str(folder) not in text and str(root) not in text
    assert not list(folder.iterdir())
    button(at, "Cancel preview").click().run()
    assert "Confirm archive" not in labels(at) and not list(folder.iterdir())
    button(at, "Preview archive").click().run()
    button(at, "Confirm archive").click().run()
    assert "Archive verified" in _words(at)
    assert "Confirm archive" not in labels(at) and len(list(folder.iterdir())) == 1
    button(at, "Sign out").click().run()
    _sign_in(at, "supervisor", password)
    assert "Preview archive" not in labels(at)
    _show(at)
    text = _words(at)
    assert "0 live · 4 archived" in text and "Archive 1 · owner" in text
    assert "Run requested" in text and "operator · Operator" in text
    assert not at.get("download_button")
    button(at, "Review local log").click().run()
    assert "1 live · 4 archived" in _words(at)
    archive.target(folder, 1).rename(folder / "preserved")
    at.run()
    assert "Activity unavailable" in _words(at) and "Run requested" not in _words(at)


def test_preview_stale_or_session_ended(ready):
    at, root, rev, password, folder = ready
    _sign_in(at, "owner", password)
    button(at, "Preview archive").click().run()
    client.review_local(root, rev)
    button(at, "Confirm archive").click().run()
    assert "Archive not confirmed" in _words(at) and not list(folder.iterdir())
    button(at, "Preview archive").click().run()
    button(at, "Sign out").click().run()
    assert probe_login._PREVIEW not in at.session_state and "Confirm archive" not in labels(at)
    assert not list(folder.iterdir())


def test_unconfigured_and_reference_launch_have_no_write_controls(ready, monkeypatch):
    at, _, _, password, folder = ready
    monkeypatch.delenv(archive.ENVIRONMENT)
    _sign_in(at, "owner", password)
    assert "Preview archive" not in labels(at) and archive.ENVIRONMENT in _words(at)
    monkeypatch.setenv(archive.ENVIRONMENT, str(folder))
    monkeypatch.setenv(audit.REFERENCE_ENVIRONMENT, str(folder))
    at.run()
    assert "Preview archive" not in labels(at) and "retained copy review" in _words(at)
    assert not list(folder.iterdir())
