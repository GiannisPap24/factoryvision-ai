"""Only dummy streams. No connection or access to the project data directory."""

import hashlib
import json
from io import BytesIO
from types import SimpleNamespace

import pytest
from scripts import acquire_training as transfer

from factoryvision.domain import training_sources as sources

DATA = b"fabricated bytes"
DIGEST = hashlib.sha256(DATA).hexdigest()
DIRECT = ["--approved-source", sources.CR7, "--download", "--retain-days", "7"]
LOCAL = [
    "--approved-source",
    sources.SYNTH,
    "--stdin",
    "--expected-bytes",
    str(len(DATA)),
    "--retain-days",
    "7",
    "--expected-sha256",
    DIGEST,
]


class Reply(BytesIO):
    status = 200

    def __init__(self):
        super().__init__(DATA)
        self.headers = {"Content-Length": str(len(DATA))}

    def getheader(self, key, default=None):
        return self.headers.get(key, default)


@pytest.fixture()
def delivery(tmp_path, monkeypatch):
    reply = Reply()
    calls = []

    def connect(host, timeout):
        assert host == "zenodo.org" and timeout == 30

        def request(method, path, headers):
            assert (method, path) == ("GET", "/api/records/14264153/files/CR7-DET.zip/content")
            calls.append(headers)

        return SimpleNamespace(
            request=request, getresponse=lambda: reply, close=lambda: calls.append("closed")
        )

    monkeypatch.setattr(transfer.http.client, "HTTPSConnection", connect)
    monkeypatch.setattr(transfer, "ROOT", tmp_path)
    monkeypatch.setattr(transfer.subprocess, "run", lambda *a, **kw: None)
    monkeypatch.setattr(transfer.shutil, "disk_usage", lambda path: SimpleNamespace(free=2**31))
    monkeypatch.setattr(sources, "CR7_BYTES", len(DATA))
    monkeypatch.setattr(sources, "CR7_MD5", hashlib.md5(DATA, usedforsecurity=False).hexdigest())
    monkeypatch.setattr(transfer.sys, "stdin", SimpleNamespace(buffer=BytesIO(DATA)))
    return reply, calls, tmp_path / "data" / "quarantine"


def test_quarantine_binds_receipt_never_extracts(delivery, capsys):
    reply, calls, base = delivery
    for args in [LOCAL, DIRECT]:
        assert transfer.main(args) == 0
        output = json.loads(capsys.readouterr().out)
        assert not output["training_allowed"] and output["status"] == "QUARANTINED"
        target = base / output["batch"]
        assert {p.name for p in target.iterdir()} == {"archive.bin", "receipt.json"}
        assert (target / "archive.bin").read_bytes() == DATA
        detail = json.loads((target / "receipt.json").read_text(encoding="utf-8"))
        assert output["receipt_sha256"] == sources.fingerprint(detail)
        assert detail["retain_days"] == 7
        assert detail["sha256"] == DIGEST and not detail["verified_contents"]
        assert detail["publisher_md5_matched"] == (args == DIRECT)
        assert detail["expected_sha256_matched"] == (args == LOCAL)
        assert detail["plan"]["source"] == args[1]
    assert len(list(base.iterdir())) == 2
    assert reply.closed and calls == [{"Accept-Encoding": "identity"}, "closed"]


@pytest.mark.parametrize(
    "argv",
    [
        [],
        DIRECT[:-2],
        DIRECT[:-1] + ["0"],
        DIRECT[:-1] + ["31"],
        DIRECT + ["--retain-days", "8"],
        ["--approved-source", sources.CR7, "--stdin", "--retain-days", "7"],
        ["--approved-source", "nattee", "--download", "--retain-days", "7"],
        ["--approved-source", sources.SYNTH, "--download", "--retain-days", "7"],
        LOCAL[:-2],
        LOCAL[:-1] + ["sensitive"],
        DIRECT + ["--expected-bytes", "3"],
        DIRECT + ["--approved-source", sources.CR7],
        LOCAL + ["--expected-sha256", DIGEST],
        LOCAL[:4] + [str(sources.MAX_ARCHIVE + 1)] + LOCAL[5:],
    ],
)
def test_bad_arguments_no_io_or_leak(delivery, capsys, argv):
    _, calls, base = delivery
    assert transfer.main(argv) == 2
    out = capsys.readouterr()
    assert not calls and not base.exists() and not out.err
    assert json.loads(out.out) == {"status": "STOPPED", "training_allowed": False}


@pytest.mark.parametrize(
    "issue", ["redirect", "short", "long", "encoding", "chunked", "digest", "sha", "space"]
)
def test_failed_receipt_no_completed_batch(delivery, monkeypatch, issue):
    reply, calls, base = delivery
    args = DIRECT
    if issue == "redirect":
        reply.status = 302
    if issue == "encoding":
        reply.headers["Content-Encoding"] = "gzip"
    if issue == "chunked":
        reply.headers["Transfer-Encoding"] = "chunked"
    if issue == "short":
        reply.truncate(3)
    if issue == "long":
        reply.write(DATA + b"extra")
        reply.seek(0)
    if issue == "space":
        monkeypatch.setattr(transfer.shutil, "disk_usage", lambda p: SimpleNamespace(free=1))
    if issue == "sha":
        args = [*DIRECT, "--expected-sha256", "b" * 64]
    if issue == "digest":
        monkeypatch.setattr(sources, "CR7_MD5", "0" * 32)
    assert transfer.main(args) == 2
    assert not list(base.rglob("receipt.json")) and not list(base.rglob("archive.bin"))
    assert not calls or calls[-1] == "closed"
