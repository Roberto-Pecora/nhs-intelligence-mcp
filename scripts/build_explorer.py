"""Build the static NHS wait explorer: explorer/index.html + data.json from nhs_intel.db.

Usage: uv run python scripts/build_explorer.py [--db PATH] [--out DIR]
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "skill" / "nhs-waiting-times" / "scripts"))

from nhs import ATTRIBUTION, METRICS, RTT_SPECIALTY, Db

from nhs_intel.config import Settings


def _num(v):
    return None if v is None else (int(v) if float(v).is_integer() else round(v, 1))


def build(db: Db) -> dict:
    weeks = [r[0] for r in db.q("SELECT DISTINCT page_last_updated FROM planned_care ORDER BY 1")]
    months = [r[0] for r in db.q("SELECT DISTINCT as_of FROM rtt ORDER BY 1")]
    regions = [r[0] for r in db.q("SELECT DISTINCT region FROM planned_care WHERE region IS NOT NULL ORDER BY 1")]
    specs = [
        r[0]
        for r in db.q(
            "SELECT specialty FROM planned_care WHERE average_wait_weeks IS NOT NULL "
            "GROUP BY 1 ORDER BY COUNT(DISTINCT provider) DESC, 1"
        )
    ]
    rtt_specs = sorted(set(RTT_SPECIALTY.values()))

    trusts = db.trusts()
    t_by_pc = {t["planned_care_name"]: i for i, t in enumerate(trusts) if t.get("planned_care_name")}
    t_by_code = {t["provider_code"]: i for i, t in enumerate(trusts) if t.get("provider_code")}
    w_idx = {w: i for i, w in enumerate(weeks)}
    m_idx = {m: i for i, m in enumerate(months)}
    s_idx = {s: i for i, s in enumerate(specs)}

    pc: dict[tuple[int, int], dict] = {}
    for r in db.q(
        "SELECT provider, specialty, metric, average_wait_weeks w, patients_seen_within_weeks p, "
        "page_last_updated d FROM planned_care"
    ):
        if r["provider"] not in t_by_pc or r["specialty"] not in s_idx:
            continue
        key = (t_by_pc[r["provider"]], s_idx[r["specialty"]])
        rec = pc.setdefault(key, {"f": [None] * len(weeks), "t": [None] * len(weeks), "f8": None, "t8": None, "fd": -1, "td": -1})
        m = "f" if r["metric"] == METRICS["first"] else "t"
        i = w_idx[r["d"]]
        rec[m][i] = _num(r["w"])
        if i > rec[m + "d"] and r["p"] is not None:
            rec[m + "8"], rec[m + "d"] = _num(r["p"]), i

    rtt: dict[tuple[int, int], list] = {}
    rs_idx = {s: i for i, s in enumerate(rtt_specs)}
    for r in db.q("SELECT provider_code, specialty, weeks, as_of FROM rtt"):
        if r["provider_code"] not in t_by_code or r["specialty"] not in rs_idx:
            continue
        key = (t_by_code[r["provider_code"]], rs_idx[r["specialty"]])
        rtt.setdefault(key, [None] * len(months))[m_idx[r["as_of"]]] = round(r["weeks"], 1)

    region_idx = {g: i for i, g in enumerate(regions)}
    return {
        "meta": {
            "built": datetime.now(UTC).date().isoformat(),
            "weeks": weeks,
            "months": [m[:7] for m in months],
            "attribution": ATTRIBUTION,
        },
        "regions": regions,
        "specs": [{"n": s, "rtt": rs_idx.get(RTT_SPECIALTY.get(s))} for s in specs],
        "rttSpecs": rtt_specs,
        "trusts": [
            {
                "n": t["name"],
                "c": t.get("provider_code"),
                "r": region_idx.get(t.get("region")),
                "q": t.get("cqc_overall_rating"),
                "u": t.get("source_url"),
            }
            for t in trusts
        ],
        "pc": [[t, s, v["f"], v["f8"], v["t"], v["t8"]] for (t, s), v in sorted(pc.items())],
        "rtt": [[t, s, v] for (t, s), v in sorted(rtt.items())],
    }


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db", type=Path, default=Settings.from_env().db_path)
    p.add_argument("--out", type=Path, default=ROOT / "dist" / "explorer")
    a = p.parse_args()
    data = build(Db(a.db))
    a.out.mkdir(parents=True, exist_ok=True)
    body = ",\n".join(f'"{k}": ' + json.dumps(v, separators=(",", ":")) for k, v in data.items() if k not in ("pc", "rtt"))
    rows = lambda k: "[\n" + ",\n".join(json.dumps(x, separators=(",", ":")) for x in data[k]) + "\n]"
    (a.out / "data.json").write_text("{" + body + ',\n"pc": ' + rows("pc") + ',\n"rtt": ' + rows("rtt") + "}\n")
    shutil.copy(ROOT / "explorer" / "index.html", a.out / "index.html")
    size = (a.out / "data.json").stat().st_size
    print(f"wrote {a.out}/ (data.json {size // 1024} KB, {len(data['trusts'])} trusts, {len(data['pc'])} trust-specialty rows)")


if __name__ == "__main__":
    main()
