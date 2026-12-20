"""Tests for cross-source trust and specialty name reconciliation."""

from __future__ import annotations

import pytest

from nhs_intel.naming import match_name, norm, rtt_specialty

PC_NAMES = [
    "Guy’s and St Thomas` NHS Foundation Trust",
    "King`s College Hospital NHS Foundation Trust",
    "Royal Berkshire Hospital NHS Foundation Trust",
    "United Lincolnshire Hospitals NHS Trust",
    "North Bristol NHS Trust",
    "University Hospitals Bristol and Weston NHS Foundation Trust",
]


def test_norm_unifies_apostrophes_and_ft():
    assert norm("Guy’s and St Thomas` NHS FT") == norm("Guy's and St Thomas' NHS Foundation Trust")


@pytest.mark.parametrize(
    ("rtt_name", "expected"),
    [
        ("Guy's and St Thomas' NHS Foundation Trust", PC_NAMES[0]),
        ("King's College Hospital NHS Foundation Trust", PC_NAMES[1]),
        ("Royal Berkshire NHS Foundation Trust", PC_NAMES[2]),
        ("United Lincolnshire Teaching Hospitals NHS Trust", PC_NAMES[3]),
    ],
)
def test_match_name_across_spellings(rtt_name: str, expected: str):
    assert match_name(rtt_name, PC_NAMES) == expected


def test_match_name_refuses_to_guess():
    assert match_name("Bristol NHS Foundation Trust", PC_NAMES) is None
    assert match_name("Nonexistent Trust", PC_NAMES) is None


@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Cardiology", "Cardiology Service"),
        ("cardiology service", "Cardiology Service"),
        ("Orthopaedics", "Trauma and Orthopaedic Service"),
        ("Ear, Nose and Throat", "Ear Nose and Throat Service"),
        ("Paediatrics", "Paediatrics"),
    ],
)
def test_rtt_specialty(name: str, expected: str):
    assert rtt_specialty(name) == expected
