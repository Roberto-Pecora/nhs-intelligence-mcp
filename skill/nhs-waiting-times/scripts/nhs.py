#!/usr/bin/env python3
"""Query NHS England waiting times and CQC ratings. Stdlib only; prints JSON.

Data: the weekly nhs_intel.db release of github.com/Roberto-Pecora/nhs-intelligence-mcp,
downloaded once, SHA-256 verified and cached for 7 days (~17 MB). Pass --db to use a local copy.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import sys
import time
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

RELEASE = "https://github.com/Roberto-Pecora/nhs-intelligence-mcp/releases/latest/download/"
CACHE = Path.home() / ".cache" / "nhs-waiting-times" / "nhs_intel.db"
MAX_AGE_S = 7 * 24 * 3600
METRICS = {"first": "first_outpatient_appointment", "treatment": "treatment"}
DEAD_BAND = 0.05
ATTRIBUTION = (
    "Contains public sector information licensed under the Open Government Licence v3.0 "
    "(NHS England RTT statistics, NHS My Planned Care, CQC ratings)."
)

# My Planned Care specialty -> NHS England RTT treatment-function group (kept in sync with
# nhs_intel.naming by tests/test_skill_parity.py).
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
ALIASES = {
    "ent": "Ear, Nose and Throat", "ear nose and throat": "Ear, Nose and Throat",
    "ortho": "Orthopaedics", "orthopedics": "Orthopaedics", "trauma and orthopaedics": "Orthopaedics",
    "t o": "Orthopaedics", "gastro": "Gastroenterology", "gynecology": "Gynaecology",
    "pediatrics": "Paediatrics", "eyes": "Ophthalmology", "respiratory medicine": "Respiratory",
    "general internal medicine": "General Medicine", "geriatrics": "Elderly Medicine",
    "neurosurgical": "Neurosurgery",
}
_FILL = {"the", "nhs", "foundation", "trust", "ft", "hospital", "hospitals"}
FILLER_TIERS = (set(), _FILL, _FILL | {"teaching", "university", "healthcare", "health", "care"})


def norm(text: str) -> str:
    s = re.sub(r"[`’‘']", "", text.lower())
    s = re.sub(r"\bnhs ft\b", "nhs foundation trust", s)
    return " ".join(re.sub(r"[^a-z0-9]+", " ", s).split())


def name_key(name: str, tier: int) -> str:
    return " ".join(w for w in norm(name).split() if w not in FILLER_TIERS[tier])


# ---- data ----------------------------------------------------------------


def _get(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "nhs-waiting-times-skill"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        return resp.read()


def fetch_db() -> tuple[Path, str | None]:
    """Cached DB path plus a warning when it could not be refreshed."""
    fresh = CACHE.exists() and time.time() - CACHE.stat().st_mtime < MAX_AGE_S
    if fresh:
        return CACHE, None
    try:
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        expected = _get(RELEASE + "nhs_intel.db.sha256").decode().split()[0]
        blob = _get(RELEASE + "nhs_intel.db")
        if hashlib.sha256(blob).hexdigest() != expected:
            raise ValueError("checksum mismatch")
        tmp = CACHE.with_suffix(".tmp")
        tmp.write_bytes(blob)
        tmp.replace(CACHE)
        return CACHE, None
    except Exception as exc:  # network down, GitHub unavailable, bad checksum
        if CACHE.exists():
            return CACHE, f"could not refresh data ({exc}); using cached copy"
        raise SystemExit(json.dumps({"error": f"could not download data: {exc}"})) from exc


class Db:
    def __init__(self, path: Path) -> None:
        if not path.exists():
            raise SystemExit(json.dumps({"error": f"database not found: {path}"}))
        self.conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
        self.conn.row_factory = sqlite3.Row

    def q(self, sql: str, params: tuple = ()) -> list[sqlite3.Row]:
        return self.conn.execute(sql, params).fetchall()

    def trusts(self) -> list[dict[str, Any]]:
        """Identity (RTT code, CQC rating) joined to My Planned Care trusts by unique name match."""
        if hasattr(self, "_trusts"):
            return self._trusts
        ids = [
            {"provider_code": r["provider_code"], "name": r["provider_name"], "planned_care_name": None,
             "region": None, "cqc_overall_rating": r["overall_rating"] or None, "source_url": None}
            for r in self.q("SELECT provider_code, provider_name, overall_rating FROM identity")
        ]
        index = []
        for tier in range(len(FILLER_TIERS)):
            idx: dict[str, list] = {}
            for t in ids:
                idx.setdefault(name_key(t["name"], tier), []).append(t)
            index.append(idx)
        out = list(ids)
        for r in self.q("SELECT provider, MAX(region) region, MAX(source_url) url FROM planned_care GROUP BY provider"):
            pc = {"planned_care_name": r["provider"], "region": r["region"], "source_url": r["url"]}
            match = None
            for tier, idx in enumerate(index):
                hits = idx.get(name_key(r["provider"], tier), [])
                if len(hits) == 1 and hits[0]["planned_care_name"] is None:
                    match = hits[0]
                    break
            if match:
                match.update(pc)
            else:
                out.append({"provider_code": None, "name": r["provider"], "cqc_overall_rating": None, **pc})
        self._trusts = sorted(out, key=lambda t: t["name"])
        return self._trusts

    def resolve_trust(self, query: str) -> dict[str, Any]:
        trusts = self.trusts()
        code = query.strip().upper()
        for t in trusts:
            if t["provider_code"] == code:
                return {"found": True, "trust": t}
        nq = norm(query)
        exact = [t for t in trusts if norm(t["name"]) == nq]
        if exact:
            return {"found": True, "trust": exact[0]}
        hits = [t for t in trusts if all(tok in norm(t["name"]).split() for tok in nq.split())]
        hits = hits or [t for t in trusts if nq and nq in norm(t["name"])]
        if len(hits) == 1:
            return {"found": True, "trust": hits[0]}
        if hits:
            return {"found": False, "reason": "ambiguous trust; retry with one of the candidates",
                    "candidates": [h["name"] for h in hits[:15]]}
        return {"found": False, "reason": f"no trust matches '{query}'; try `trusts --search`"}

    def specialties(self) -> list[str]:
        return [r[0] for r in self.q("SELECT DISTINCT specialty FROM planned_care ORDER BY 1")]

    def resolve_specialty(self, query: str) -> str | None:
        nq = norm(re.sub(r"\s+service$", "", query.strip(), flags=re.IGNORECASE))
        if nq in ALIASES:
            return ALIASES[nq]
        for s in self.specialties():
            if norm(s) == nq:
                return s
        for pc, rtt in RTT_SPECIALTY.items():
            if norm(rtt) == norm(query) or norm(re.sub(r" Service$", "", rtt)) == nq:
                return pc
        hits = [s for s in self.specialties() if nq in norm(s)]
        return hits[0] if len(hits) == 1 else None

    def latest_waits(self, provider: str, specialty: str | None) -> list[dict[str, Any]]:
        sql = ("SELECT specialty, metric, average_wait_weeks, patients_seen_within_weeks, page_last_updated "
               "FROM planned_care p1 WHERE provider = ? AND page_last_updated = (SELECT MAX(page_last_updated) "
               "FROM planned_care p2 WHERE p2.provider = p1.provider)")
        params: tuple = (provider,)
        if specialty:
            sql, params = sql + " AND specialty = ?", params + (specialty,)
        out: dict[str, dict[str, Any]] = {}
        for r in self.q(sql + " ORDER BY specialty", params):
            rec = out.setdefault(r["specialty"], {"specialty": r["specialty"], "as_of": r["page_last_updated"]})
            rec["first_appointment" if r["metric"] == METRICS["first"] else "treatment"] = {
                "average_wait_weeks": _num(r["average_wait_weeks"]),
                "eight_in_ten_within_weeks": _num(r["patients_seen_within_weeks"]),
            }
        return list(out.values())

    def weekly(self, provider: str, specialty: str, metric: str) -> list[tuple[date, float]]:
        rows = self.q("SELECT page_last_updated d, average_wait_weeks w FROM planned_care WHERE provider = ? "
                      "AND specialty = ? AND metric = ? AND average_wait_weeks IS NOT NULL", (provider, specialty, metric))
        return [(date.fromisoformat(r["d"]), float(r["w"])) for r in rows]

    def monthly(self, code: str, rtt_specialty: str) -> list[tuple[date, float]]:
        rows = self.q("SELECT as_of, weeks FROM rtt WHERE provider_code = ? AND specialty = ?", (code, rtt_specialty))
        return [(date.fromisoformat(r["as_of"]), float(r["weeks"])) for r in rows]


def _num(v: float | None) -> float | int | None:
    return None if v is None else (int(v) if float(v).is_integer() else round(v, 1))


def _r(v: float | None) -> float | None:
    return None if v is None else (round(v, 3) if abs(v) < 1 else round(v, 1))


def trend(points: list[tuple[date, float]]) -> dict[str, Any] | None:
    """Earliest vs latest point; moves under 5% of the start are flat."""
    if len(points) < 2:
        return None
    pts = sorted(points)
    (d0, w0), (d1, w1) = pts[0], pts[-1]
    delta = w1 - w0
    if w0 == 0:
        direction = "worsening" if delta > 0 else "flat"
    elif abs(delta) < DEAD_BAND * w0:
        direction = "flat"
    else:
        direction = "worsening" if delta > 0 else "improving"
    return {
        "start": {"weeks": _r(w0), "as_of": d0.isoformat()}, "end": {"weeks": _r(w1), "as_of": d1.isoformat()},
        "delta_weeks": _r(delta), "pct_change": _r(delta / w0) if w0 > 0 else None, "direction": direction,
        "series": [{"weeks": _r(w), "as_of": d.isoformat()} for d, w in pts],
    }


# ---- commands --------------------------------------------------------------


def cmd_info(db: Db, _: argparse.Namespace) -> dict[str, Any]:
    pc = db.q("SELECT MIN(page_last_updated) a, MAX(page_last_updated) b, COUNT(DISTINCT provider) n, "
              "COUNT(DISTINCT specialty) s, COUNT(DISTINCT page_last_updated) w FROM planned_care")[0]
    rtt = db.q("SELECT MIN(as_of) a, MAX(as_of) b, COUNT(DISTINCT provider_code) n, COUNT(DISTINCT as_of) m FROM rtt")[0]
    return {
        "my_planned_care": {"latest": pc["b"], "earliest": pc["a"], "weekly_snapshots": pc["w"],
                            "trusts": pc["n"], "specialties": pc["s"]},
        "rtt": {"latest_month": rtt["b"][:7], "earliest_month": rtt["a"][:7], "months": rtt["m"], "trusts": rtt["n"]},
        "cqc_rated_trusts": db.q("SELECT COUNT(*) FROM identity WHERE overall_rating IS NOT NULL AND overall_rating != ''")[0][0],
        "regions": [r[0] for r in db.q("SELECT DISTINCT region FROM planned_care ORDER BY 1")],
        "attribution": ATTRIBUTION,
    }


def cmd_trusts(db: Db, a: argparse.Namespace) -> dict[str, Any]:
    trusts = db.trusts()
    if a.region:
        trusts = [t for t in trusts if t["region"] and norm(t["region"]) == norm(a.region)]
    if a.search:
        trusts = [t for t in trusts if all(tok in norm(t["name"]) for tok in norm(a.search).split())]
    return {"count": len(trusts), "trusts": trusts}


def cmd_specialties(db: Db, _: argparse.Namespace) -> dict[str, Any]:
    rows = db.q("SELECT specialty, COUNT(DISTINCT provider) n FROM planned_care WHERE average_wait_weeks IS NOT NULL "
                "GROUP BY 1 ORDER BY n DESC")
    return {"count": len(rows), "specialties": [
        {"name": r["specialty"], "trusts_reporting": r["n"], "rtt_equivalent": RTT_SPECIALTY.get(r["specialty"])} for r in rows]}


def _need(db: Db, a: argparse.Namespace, specialty_required: bool = True):
    res = db.resolve_trust(a.trust) if getattr(a, "trust", None) else None
    if res is not None and not res["found"]:
        return None, None, res
    spec = None
    if getattr(a, "specialty", None):
        spec = db.resolve_specialty(a.specialty)
        if spec is None:
            return None, None, {"found": False, "reason": f"unknown specialty '{a.specialty}'; see `specialties`"}
    elif specialty_required:
        return None, None, {"found": False, "reason": "--specialty is required"}
    return (res["trust"] if res else None), spec, None


def cmd_wait(db: Db, a: argparse.Namespace) -> dict[str, Any]:
    trust, spec, err = _need(db, a, specialty_required=False)
    if err:
        return err
    if not trust["planned_care_name"]:
        return {"found": False, "trust": trust["name"], "reason": "trust does not publish on My Planned Care"}
    waits = db.latest_waits(trust["planned_care_name"], spec)
    if not waits:
        return {"found": False, "trust": trust["name"], "specialty": spec, "reason": "no current data"}
    return {"found": True, "trust": trust["name"], "region": trust["region"], "source_url": trust["source_url"], "waits": waits}


def cmd_rank(db: Db, a: argparse.Namespace) -> dict[str, Any]:
    _, spec, err = _need(db, a)
    if err:
        return err
    sql = ("SELECT region, provider, average_wait_weeks w, page_last_updated d FROM planned_care p1 WHERE metric = ? "
           "AND specialty = ? AND page_last_updated = (SELECT MAX(page_last_updated) FROM planned_care p2 "
           "WHERE p2.provider = p1.provider)")
    params: tuple = (METRICS[a.metric], spec)
    if a.region:
        sql, params = sql + " AND region = ?", params + (a.region,)
    rows = [{"region": r["region"], "provider": r["provider"], "weeks": _num(r["w"]), "as_of": r["d"]} for r in db.q(sql, params)]
    known = sorted((r for r in rows if r["weeks"] is not None), key=lambda r: r["provider"])
    known.sort(key=lambda r: r["weeks"], reverse=not a.shortest)
    unknown = sorted((r for r in rows if r["weeks"] is None), key=lambda r: r["provider"])
    ranked = (known + unknown)[: a.limit] if a.limit else known + unknown
    return {"specialty": spec, "metric": METRICS[a.metric], "region": a.region,
            "order": "shortest_first" if a.shortest else "longest_first",
            "trusts_without_figure": len(unknown), "count": len(ranked), "trusts": ranked}


def cmd_trend(db: Db, a: argparse.Namespace) -> dict[str, Any]:
    trust, spec, err = _need(db, a)
    if err:
        return err
    out: dict[str, Any] = {"trust": trust["name"], "provider_code": trust["provider_code"], "specialty": spec}
    if trust["planned_care_name"]:
        out["weekly_my_planned_care"] = trend(db.weekly(trust["planned_care_name"], spec, METRICS[a.metric]))
    rtt_spec = RTT_SPECIALTY.get(spec)
    if trust["provider_code"] and rtt_spec:
        out["monthly_rtt_median"] = trend(db.monthly(trust["provider_code"], rtt_spec))
    elif not rtt_spec:
        out["monthly_rtt_median"] = None
        out["note"] = f"'{spec}' has no RTT equivalent; only the weekly series is available"
    out["found"] = bool(out.get("weekly_my_planned_care") or out.get("monthly_rtt_median"))
    return out


def cmd_profile(db: Db, a: argparse.Namespace) -> dict[str, Any]:
    trust, spec, err = _need(db, a)
    if err:
        return err
    current = db.latest_waits(trust["planned_care_name"], spec) if trust["planned_care_name"] else []
    t = cmd_trend(db, a)
    return {"found": True, "trust": trust, "specialty": spec, "current": current[0] if current else None,
            "weekly_trend": t.get("weekly_my_planned_care"), "monthly_rtt_trend": t.get("monthly_rtt_median"),
            "cqc_overall_rating": trust["cqc_overall_rating"], "attribution": ATTRIBUTION}


def cmd_sql(db: Db, a: argparse.Namespace) -> dict[str, Any]:
    if not re.match(r"^\s*(select|with)\b", a.query, re.IGNORECASE):
        return {"error": "read-only: only SELECT/WITH queries are allowed"}
    try:
        rows = db.q(a.query)
    except sqlite3.Error as exc:
        return {"error": str(exc)}
    return {"count": len(rows), "rows": [dict(r) for r in rows[: a.limit]]}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="nhs.py", description=__doc__)
    p.add_argument("--db", type=Path, help="local nhs_intel.db (skips download)")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("info", help="snapshot dates, coverage, attribution")
    s = sub.add_parser("trusts", help="list/search trusts")
    s.add_argument("--search")
    s.add_argument("--region")
    sub.add_parser("specialties", help="specialties with coverage and RTT mapping")
    s = sub.add_parser("wait", help="latest waits for a trust (one or all specialties)")
    s.add_argument("--trust", required=True)
    s.add_argument("--specialty")
    s = sub.add_parser("rank", help="rank trusts by latest wait for a specialty")
    s.add_argument("--specialty", required=True)
    s.add_argument("--region")
    s.add_argument("--metric", choices=METRICS, default="first")
    s.add_argument("--shortest", action="store_true", help="shortest wait first")
    s.add_argument("--limit", type=int)
    for name, helptext in (("trend", "weekly + monthly wait trend"), ("profile", "wait + trend + CQC rating")):
        s = sub.add_parser(name, help=helptext)
        s.add_argument("--trust", required=True)
        s.add_argument("--specialty", required=True)
        s.add_argument("--metric", choices=METRICS, default="first")
    s = sub.add_parser("sql", help="read-only SQL against the snapshot")
    s.add_argument("query")
    s.add_argument("--limit", type=int, default=200)

    a = p.parse_args(argv)
    path, warning = (a.db, None) if a.db else fetch_db()
    result = globals()[f"cmd_{a.cmd}"](Db(path), a)
    if warning and isinstance(result, dict):
        result["warning"] = warning
    print(json.dumps(result, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
