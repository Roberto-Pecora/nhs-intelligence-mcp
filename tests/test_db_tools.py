"""MCP tools end to end against a SQLite DB shaped like the published release.

The published DB was seeded before ``identity.planned_care_name`` existed and
spells trusts and specialties differently across tables; these tests pin that
the tools still join correctly.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from nhs_intel import server
from nhs_intel.ingest.load_db import _ensure_schema

PC = "Guy’s and St Thomas` NHS Foundation Trust"
RTT_NAME = "Guy's and St Thomas' NHS Foundation Trust"


@pytest.fixture
def db(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "nhs_intel.db"
    with sqlite3.connect(path) as conn:
        conn.executescript(
            """
            CREATE TABLE rtt (provider_code TEXT, specialty TEXT, weeks REAL, as_of TEXT,
                PRIMARY KEY (provider_code, specialty, as_of));
            CREATE TABLE planned_care (region TEXT, provider TEXT, specialty TEXT, source_url TEXT,
                metric TEXT, average_wait_weeks REAL, patients_seen_within_weeks REAL,
                page_last_updated TEXT);
            CREATE TABLE identity (provider_code TEXT PRIMARY KEY, provider_name TEXT,
                cqc_provider_id TEXT, overall_rating TEXT);
            """
        )
        conn.execute("INSERT INTO identity VALUES ('RJ1', ?, '', 'Good')", (RTT_NAME,))
        conn.executemany(
            "INSERT INTO rtt VALUES ('RJ1', 'Cardiology Service', ?, ?)",
            [(13.0, "2026-02-01"), (15.0, "2026-09-01")],
        )
        conn.executemany(
            "INSERT INTO planned_care VALUES ('London', ?, 'Cardiology', '', ?, ?, ?, ?)",
            [
                (PC, "first_outpatient_appointment", 11, 18, "2026-08-21"),
                (PC, "first_outpatient_appointment", 12, 19, "2026-11-20"),
                (PC, "treatment", 20, 30, "2026-11-20"),
            ],
        )
    monkeypatch.setenv("NHS_INTEL_DB", str(path))
    return path


def test_trust_profile_by_code_joins_all_sources(db: Path):
    p = server.trust_profile("RJ1", "Cardiology")
    assert p["found"] is True
    assert p["current"]["weeks"] == 12
    assert p["trend"]["direction"] == "worsening"
    assert p["rating"] == {"overall": "Good"}


@pytest.mark.parametrize("name", [PC, RTT_NAME, "Guy's and St Thomas'"])
def test_trust_profile_by_name_accepts_either_spelling(db: Path, name: str):
    assert server.trust_profile(name, "Cardiology", by_name=True)["provider_code"] == "RJ1"


def test_wait_time_trend_accepts_planned_care_specialty(db: Path):
    t = server.wait_time_trend("RJ1", "Cardiology")
    assert t["found"] is True
    assert t["delta_weeks"] == pytest.approx(2.0)


def test_lookup_wait_time_tolerates_apostrophes(db: Path):
    assert server.lookup_wait_time(RTT_NAME, "Cardiology")["weeks"] == 12


def test_unknown_trust_is_not_guessed(db: Path):
    assert server.trust_profile("Bristol NHS Foundation Trust", "Cardiology", by_name=True)["found"] is False


def test_schema_migration_adds_planned_care_name(db: Path):
    with sqlite3.connect(db) as conn:
        _ensure_schema(conn)
        cols = {r[1] for r in conn.execute("PRAGMA table_info(identity)")}
    assert "planned_care_name" in cols


@pytest.mark.parametrize("trust", ["RJ1", RTT_NAME, PC])
def test_get_trust_rating_by_code_or_name(db: Path, trust: str):
    r = server.get_trust_rating(trust)
    assert r["found"] is True
    assert r["overall"] == "Good"


def test_get_trust_rating_unknown(db: Path):
    assert server.get_trust_rating("Nonexistent Trust")["found"] is False
