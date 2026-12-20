"""Download the published nhs_intel.db on first use and refresh it weekly.

The server needs no setup script: if the DB is missing or older than
``MAX_AGE_S``, the latest GitHub release is fetched, SHA-256 verified and
swapped in atomically. A failed refresh keeps the existing copy.
"""

from __future__ import annotations

import hashlib
import sys
import time
import urllib.request
from pathlib import Path

RELEASE = "https://github.com/Roberto-Pecora/nhs-intelligence-mcp/releases/latest/download/"
MAX_AGE_S = 7 * 24 * 3600


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "nhs-intelligence-mcp"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def ensure_db(path: Path, max_age_s: float = MAX_AGE_S, base_url: str = RELEASE) -> Path:
    """Return ``path``, downloading or refreshing it from the release if stale."""
    if path.exists() and time.time() - path.stat().st_mtime < max_age_s:
        return path
    try:
        expected = _get(base_url + "nhs_intel.db.sha256").decode().split()[0]
        blob = _get(base_url + "nhs_intel.db")
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError("checksum mismatch")
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_bytes(blob)
        tmp.replace(path)
    except Exception as exc:  # offline, GitHub down, bad checksum
        if not path.exists():
            raise RuntimeError(f"could not download nhs_intel.db: {exc}") from exc
        print(f"nhs-intel: refresh failed ({exc}); using cached DB", file=sys.stderr)
    return path
