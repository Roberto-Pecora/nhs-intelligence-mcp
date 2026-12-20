"""The Agensi skill inlines naming and trend logic (scripts must run standalone); keep it in step."""

from __future__ import annotations

import importlib.util
from datetime import date
from pathlib import Path

import pytest

from nhs_intel import naming
from nhs_intel.analysis import compute_trend
from nhs_intel.domain import WaitTimePoint

_PATH = Path(__file__).parents[1] / "skill" / "nhs-waiting-times" / "scripts" / "nhs.py"
_spec = importlib.util.spec_from_file_location("skill_nhs", _PATH)
skill = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(skill)


def test_specialty_map_matches():
    assert skill.RTT_SPECIALTY == naming.RTT_SPECIALTY


def test_filler_tiers_match():
    assert [set(t) for t in skill.FILLER_TIERS] == [set(t) for t in naming.FILLER_TIERS]


@pytest.mark.parametrize("name", ["Guy’s and St Thomas` NHS FT", "King's College Hospital", "Wrightington, Wigan and Leigh"])
def test_norm_matches(name: str):
    assert skill.norm(name) == naming.norm(name)
    assert skill.name_key(name, 2) == naming.name_key(name, 2)


@pytest.mark.parametrize("weeks", [(10.0, 5.0), (10.0, 10.4), (0.0, 3.0), (20.0, 30.0)])
def test_trend_matches_compute_trend(weeks: tuple[float, float]):
    days = [date(2026, 8, 21), date(2026, 11, 20)]
    ref = compute_trend([WaitTimePoint("X", "Y", w, d) for w, d in zip(weeks, days)])
    got = skill.trend(list(zip(days, weeks)))
    assert got["direction"] == ref.direction.value
    assert got["delta_weeks"] == pytest.approx(ref.delta_weeks, abs=0.05)
