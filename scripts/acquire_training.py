"""5K.2.2 explicit quarantine only. No imports into the app, extraction or model use."""

import argparse
import hashlib
import http.client
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

from factoryvision.domain import training_sources as sources

ROOT = Path(__file__).resolve().parents[1]
CHUNK = 1024**2


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ValueError("Invalid acquisition arguments.")


def _directory():
    base = ROOT / "data" / "quarantine"
    if base.resolve() != base:
        raise ValueError("Unexpected destination.")
    subprocess.run(
        ["git", "check-ignore", "-q", "--", "data/quarantine/receipt.json"],
        cwd=ROOT,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    base.mkdir(parents=True, exist_ok=True)
    if base.resolve() != base or shutil.disk_usage(base).free < sources.MAX_ARCHIVE + CHUNK:
        raise ValueError("Destination unavailable.")
    return Path(tempfile.mkdtemp(prefix="5k2-", dir=base))


def _receive(stream, directory, source, expected, size, days):
    sha = hashlib.sha256()
    # Publisher's transfer checksum only. Never use MD5 to authenticate a release.
    md5 = hashlib.md5(usedforsecurity=False) if source == sources.CR7 else None
    total = 0
    partial = directory / "archive.partial"
    with partial.open("xb") as target:
        while chunk := stream.read(min(CHUNK, size - total + 1)):
            total += len(chunk)
            if total > size:
                raise ValueError("Over budget.")
            sha.update(chunk)
            if md5 is not None:
                md5.update(chunk)
            target.write(chunk)
    if total != size or (md5 is not None and md5.hexdigest() != sources.CR7_MD5):
        raise ValueError("Incomplete or unexpected transfer.")
    if expected and sha.hexdigest() != expected:
        raise ValueError("Unexpected digest.")
    receipt = {
        "schema": sources.RECEIPT_SCHEMA,
        "retain_days": days,
        "status": "QUARANTINED",
        "received_at": datetime.now(UTC).isoformat(),
        "bytes": total,
        "sha256": sha.hexdigest(),
        "expected_sha256_matched": expected is not None,
        "publisher_md5_matched": md5 is not None,
        "verified_contents": False,
        "plan": sources.plan(source),
    }
    # The receipt is written last. Incomplete directories must never be reused.
    partial.rename(directory / "archive.bin")
    with (directory / "receipt.json").open("x", encoding="utf-8") as handle:
        json.dump(receipt, handle, indent=2)
    return receipt


def _download(directory, expected, days):
    url = urlsplit(sources.CR7_URL)
    connection = http.client.HTTPSConnection(url.hostname, timeout=30)
    try:
        connection.request("GET", url.path, headers={"Accept-Encoding": "identity"})
        with connection.getresponse() as response:
            if (
                response.status != 200
                or response.getheader("Content-Encoding", "identity") != "identity"
                or response.getheader("Transfer-Encoding") is not None
                or response.getheader("Content-Length") != str(sources.CR7_BYTES)
            ):
                raise ValueError("Unexpected publisher response.")
            return _receive(response, directory, sources.CR7, expected, sources.CR7_BYTES, days)
    finally:
        connection.close()


def main(argv=None):
    parser = _Parser(description=__doc__, allow_abbrev=False)
    parser.add_argument(
        "--approved-source", choices=sources.RECEIVABLE, required=True, action="append"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--download", action="store_true", help="CR7-DET only")
    mode.add_argument("--stdin", action="store_true", help="Kaggle v2 archive bytes only")
    parser.add_argument("--expected-bytes", type=int, action="append")
    parser.add_argument("--retain-days", type=int, required=True, action="append")
    parser.add_argument("--expected-sha256", action="append")
    try:
        args = parser.parse_args(argv)
        (source,) = args.approved_source
        (days,) = args.retain_days
        if not 1 <= days <= sources.MAX_RETENTION_DAYS:
            raise ValueError("Invalid retention period.")
        (digest,) = args.expected_sha256 or [None]
        (size,) = args.expected_bytes or [None]
        if digest is not None and (
            len(digest) != 64 or any(c not in "0123456789abcdef" for c in digest)
        ):
            raise ValueError("Invalid digest.")
        if args.download:
            if source != sources.CR7 or size is not None:
                raise ValueError("Invalid mode.")
            directory = _directory()
            receipt = _download(directory, digest, days)
        else:
            if (
                source != sources.SYNTH
                or not digest
                or not size
                or not 0 < size <= sources.MAX_ARCHIVE
            ):
                raise ValueError("Missing or invalid receipt details.")
            directory = _directory()
            receipt = _receive(sys.stdin.buffer, directory, source, digest, size, days)
    except (ValueError, OSError, subprocess.SubprocessError, http.client.HTTPException):
        print(json.dumps({"status": "STOPPED", "training_allowed": False}))
        return 2
    print(
        json.dumps(
            {
                "batch": directory.name,
                "status": receipt["status"],
                "training_allowed": False,
                "receipt_sha256": sources.fingerprint(receipt),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
