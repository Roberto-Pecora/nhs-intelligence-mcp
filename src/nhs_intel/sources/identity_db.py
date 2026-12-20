"""SQLite-backed trust-identity source.

Reads the ``identity`` table populated by ``nhs-intel-load-db``. The My Planned
Care name is taken from ``identity.planned_care_name`` when set, otherwise
reconciled against the ``planned_care`` table by name (see ``nhs_intel.naming``).
DBs built before ``planned_care_name`` existed are read without it.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from nhs_intel.domain import TrustIdentity
from nhs_intel.naming import match_name


class TrustIdentityDbMap:
    """Look up a trust's cross-source identity from the SQLite ``identity`` table."""

    def __init__(self, db_path: Path) -> None:
        self._db_path = db_path

    def _load(self) -> tuple[list[sqlite3.Row], list[str]]:
        with sqlite3.connect(self._db_path) as conn:
            conn.row_factory = sqlite3.Row
            cols = {r[1] for r in conn.execute("PRAGMA table_info(identity)")}
            pc_col = "planned_care_name" if "planned_care_name" in cols else "NULL AS planned_care_name"
            rows = conn.execute(
                f"SELECT provider_code, provider_name, {pc_col}, cqc_provider_id, overall_rating "
                "FROM identity"
            ).fetchall()
            pc_names = [r[0] for r in conn.execute("SELECT DISTINCT provider FROM planned_care")]
        return rows, pc_names

    @staticmethod
    def _identity(row: sqlite3.Row, pc_names: list[str]) -> TrustIdentity:
        pc_name = row["planned_care_name"] or match_name(row["provider_name"], pc_names)
        return TrustIdentity(
            provider_code=row["provider_code"],
            provider_name=row["provider_name"],
            planned_care_name=pc_name,
            cqc_provider_id=row["cqc_provider_id"] or None,
            overall_rating=row["overall_rating"] or None,
        )

    def by_code(self, provider_code: str) -> TrustIdentity | None:
        """Resolve identity from an RTT provider code, or None if unmapped."""
        rows, pc_names = self._load()
        code = provider_code.strip().upper()
        row = next((r for r in rows if r["provider_code"] == code), None)
        return self._identity(row, pc_names) if row else None

    def by_name(self, provider_name: str) -> TrustIdentity | None:
        """Resolve identity from a trust name (RTT or My Planned Care spelling)."""
        rows, pc_names = self._load()
        for row in rows:
            if row["planned_care_name"] == provider_name:
                return self._identity(row, pc_names)
        hit = match_name(provider_name, [r["provider_name"] for r in rows])
        if hit is None:
            pc_hit = match_name(provider_name, pc_names)
            if pc_hit is not None:
                hit = match_name(pc_hit, [r["provider_name"] for r in rows])
        row = next((r for r in rows if r["provider_name"] == hit), None) if hit else None
        return self._identity(row, pc_names) if row else None
