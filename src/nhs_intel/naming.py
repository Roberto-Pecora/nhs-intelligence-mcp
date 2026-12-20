"""Name reconciliation across sources: trust names and specialty names.

RTT, CQC and My Planned Care spell the same trust differently ("King`s" vs
"King's", "NHS FT", an extra "Teaching" or "Hospital"), and name specialties
differently ("Cardiology" vs "Cardiology Service"). Matching tries progressively
looser keys and accepts a trust match only when it is unique, so a join is never
guessed.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

# My Planned Care specialty -> NHS England RTT treatment-function group.
# Specialties absent here have no clean RTT equivalent (RTT folds them into "Other - ...").
RTT_SPECIALTY = {
    "Cardiology": "Cardiology Service",
    "Cardiothoracic Surgery": "Cardiothoracic Surgery Service",
    "Dermatology": "Dermatology Service",
    "Ear, Nose and Throat": "Ear Nose and Throat Service",
    "Elderly Medicine": "Elderly Medicine Service",
    "Gastroenterology": "Gastroenterology Service",
    "General Medicine": "General Internal Medicine Service",
    "General Surgery": "General Surgery Service",
    "Gynaecology": "Gynaecology Service",
    "Neurology": "Neurology Service",
    "Neurosurgery": "Neurosurgical Service",
    "Ophthalmology": "Ophthalmology Service",
    "Oral Surgery": "Oral Surgery Service",
    "Orthopaedics": "Trauma and Orthopaedic Service",
    "Plastic Surgery": "Plastic Surgery Service",
    "Respiratory": "Respiratory Medicine Service",
    "Rheumatology": "Rheumatology Service",
    "Urology": "Urology Service",
    "Cardiac Surgery": "Cardiothoracic Surgery Service",
    "Thoracic Surgery": "Cardiothoracic Surgery Service",
}

_BASE_FILLER = {"the", "nhs", "foundation", "trust", "ft", "hospital", "hospitals"}
FILLER_TIERS = (
    frozenset(),
    frozenset(_BASE_FILLER),
    frozenset(_BASE_FILLER | {"teaching", "university", "healthcare", "health", "care"}),
)


def norm(text: str) -> str:
    """Lower-case, drop apostrophe variants and punctuation, collapse spaces."""
    s = text.lower()
    s = re.sub(r"[`’‘']", "", s)
    s = re.sub(r"\bnhs ft\b", "nhs foundation trust", s)
    s = re.sub(r"[^a-z0-9]+", " ", s)
    return " ".join(s.split())


def name_key(name: str, tier: int) -> str:
    """``norm(name)`` minus the filler words of ``tier`` (0 = exact)."""
    return " ".join(w for w in norm(name).split() if w not in FILLER_TIERS[tier])


def match_name(name: str, candidates: Iterable[str]) -> str | None:
    """The single candidate naming the same trust as ``name``, or None.

    Tries each key tier in turn; a tier with more than one hit is ambiguous and
    yields None rather than a guess.
    """
    pool = list(dict.fromkeys(candidates))
    for tier in range(len(FILLER_TIERS)):
        key = name_key(name, tier)
        hits = [c for c in pool if name_key(c, tier) == key]
        if len(hits) == 1:
            return hits[0]
        if len(hits) > 1:
            return None
    return None


def rtt_specialty(specialty: str) -> str:
    """Map a My Planned Care or RTT specialty name to its RTT name.

    Unknown names pass through unchanged, so an exact RTT name still works.
    """
    key = norm(specialty)
    for pc, rtt in RTT_SPECIALTY.items():
        if key in (norm(pc), norm(rtt)):
            return rtt
    return specialty
