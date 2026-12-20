"""ensure_db: download, checksum, refresh and offline fallback, against a local file:// release."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from nhs_intel.fetch import ensure_db


def _release(tmp_path: Path, blob: bytes, digest: str | None = None) -> str:
    rel = tmp_path / "release"
    rel.mkdir()
    (rel / "nhs_intel.db").write_bytes(blob)
    (rel / "nhs_intel.db.sha256").write_text(f"{digest or hashlib.sha256(blob).hexdigest()}  nhs_intel.db\n")
    return rel.as_uri() + "/"


def test_downloads_when_missing(tmp_path: Path):
    db = tmp_path / "cache" / "nhs_intel.db"
    ensure_db(db, base_url=_release(tmp_path, b"v1"))
    assert db.read_bytes() == b"v1"


def test_fresh_copy_is_not_refetched(tmp_path: Path):
    db = tmp_path / "nhs_intel.db"
    db.write_bytes(b"local")
    ensure_db(db, base_url=_release(tmp_path, b"remote"))
    assert db.read_bytes() == b"local"


def test_stale_copy_is_refreshed(tmp_path: Path):
    db = tmp_path / "nhs_intel.db"
    db.write_bytes(b"old")
    os.utime(db, (0, 0))
    ensure_db(db, base_url=_release(tmp_path, b"new"))
    assert db.read_bytes() == b"new"


def test_bad_checksum_keeps_existing_copy(tmp_path: Path):
    db = tmp_path / "nhs_intel.db"
    db.write_bytes(b"old")
    os.utime(db, (0, 0))
    ensure_db(db, base_url=_release(tmp_path, b"evil", digest="0" * 64))
    assert db.read_bytes() == b"old"


def test_no_copy_and_no_network_raises(tmp_path: Path):
    with pytest.raises(RuntimeError):
        ensure_db(tmp_path / "nhs_intel.db", base_url=(tmp_path / "missing").as_uri() + "/")
